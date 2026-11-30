"""Supplementary orchestration only; frozen runtime components are imported unchanged."""
import hashlib
import json
import os
import platform
import socket
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from importlib import metadata

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def utc_id():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ_') + uuid.uuid4().hex[:6]


def read(path):
    return json.loads(Path(path).read_text())


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def preservation():
    snapshot = read(HERE / 'preservation_snapshot.json')
    changed = [p for p, v in snapshot['files'].items()
               if not (ROOT / p).is_file() or digest(ROOT / p) != v['sha256']]
    return {'checked_files': len(snapshot['files']), 'changed_or_missing': changed,
            'unchanged': not changed, 'git_attestation': snapshot['git_status']}


def environment():
    packages = {}
    for name in ['Flask', 'playwright', 'matplotlib', 'numpy', 'psutil']:
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    value = {'os': platform.system(), 'release': platform.release(),
             'architecture': platform.machine(), 'python': sys.version,
             'python_executable': sys.executable, 'packages': packages,
             'llm_environment_variables_set': sorted(k for k in os.environ if k.startswith('PCRAWLER_LLM_')),
             'accelerator': 'not independently verified', 'ram_bytes': None,
             'chromium_version': None, 'browser_ready': False, 'model_ready': False}
    value['logical_cpu_count'] = os.cpu_count()
    if platform.system() == 'Darwin':
        try:
            r = subprocess.run(['system_profiler', 'SPDisplaysDataType', '-json'], capture_output=True,
                               text=True, timeout=5)
            displays = json.loads(r.stdout).get('SPDisplaysDataType', [])
            value['accelerator'] = [{k: item[k] for k in ['sppci_model', 'spdisplays_metal'] if k in item} for item in displays]
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    try:
        import psutil
        value['ram_bytes'] = psutil.virtual_memory().total
        value['available_ram_bytes'] = psutil.virtual_memory().available
    except ImportError:
        pass
    s = socket.socket()
    try:
        s.bind(('127.0.0.1', 0))
        value['loopback_bind'] = True
    except OSError as e:
        value['loopback_bind'] = False
        value['loopback_error'] = str(e)
    finally:
        s.close()
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            value['chromium_executable_exists'] = Path(p.chromium.executable_path).exists()
            b = p.chromium.launch(headless=True)
            value['chromium_version'] = b.version
            b.close()
            value['browser_ready'] = value['loopback_bind']
    except Exception as e:
        value['browser_error'] = type(e).__name__ + ': ' + str(e)[:200]
    # Never probe remote services or disclose configured endpoint credentials.
    from agents.exploration_agent import load_configuration
    try:
        config = load_configuration()
        from urllib.parse import urlparse
        if urlparse(config['base_url']).hostname not in {'127.0.0.1', 'localhost', '::1'}:
            raise RuntimeError('Supplementary runner permits local inference only')
        value['configured_model'] = config['model']
        value['timeout_seconds'] = config['timeout']
        with urlopen(config['base_url'].removesuffix('/chat/completions') + '/models', timeout=3) as r:
            value['installed_models'] = [v['id'] for v in json.load(r).get('data', [])]
        value['model_ready'] = config['model'] in value['installed_models']
    except Exception as e:
        value['model_error'] = type(e).__name__
        value.setdefault('installed_models', [])
    return value


def execute(command, directory, timeout=1800, model=None):
    """Fresh attempt directory; process group termination preserves partial artifacts."""
    import signal
    import resource
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    if model:
        env['PCRAWLER_LLM_MODEL'] = model
    write_new(directory / 'command.json', {'argv': command, 'model': model, 'timeout_seconds': timeout})
    start = time.monotonic()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    status, code = 'failed', None
    with (directory / 'stdout.txt').open('x') as out, (directory / 'stderr.txt').open('x') as err:
        p = subprocess.Popen(command, cwd=ROOT, env=env, stdout=out, stderr=err, start_new_session=True)
        try:
            code = p.wait(timeout=timeout)
            status = 'completed' if code == 0 else 'failed'
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as e:
            status = 'timeout' if isinstance(e, subprocess.TimeoutExpired) else 'interrupted'
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
    result = {'status': status, 'returncode': code, 'elapsed_seconds': time.monotonic() - start}
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    result.update(child_user_cpu_seconds=after.ru_utime - before.ru_utime,
                  child_system_cpu_seconds=after.ru_stime - before.ru_stime,
                  cumulative_children_peak_rss_bytes=after.ru_maxrss * (1 if platform.system() == 'Darwin' else 1024),
                  memory_boundary='Cumulative RUSAGE_CHILDREN high-water mark for this runner, not per-request memory')
    write_new(directory / 'process_result.json', result)
    return result


def py(script, *args):
    return [sys.executable, '-B', str(ROOT / script), *map(str, args)]

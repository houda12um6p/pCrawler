import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.generate_research_report import generate
from scripts.run_pcrawler_pipeline import make_parser, validate_cli


REQUIRED = [
    "README.md",
    "requirements.txt",
    "docs/quickstart.md",
    "docs/reproducibility.md",
    "docs/paper/pCrawler_paper_houda_nour_aya.pdf",
    "docs/slides/slides.pdf",
    "scripts/run_pcrawler_pipeline.py",
    "scripts/generate_research_report.py",
    "scripts/check_research_cli.py",
    "scripts/check_research_report.py",
    "scripts/check_release_readiness.py",
    "data/benchmarks/pcrawler_research/manifest.json",
    "data/benchmarks/pcrawler_research/ground_truth.json"
]


def fixture_running():
    try:
        with urlopen("http://127.0.0.1:8000/dynamic-panels", timeout=1):
            return True
    except (OSError, URLError):
        return False


def check_files():
    missing = [name for name in REQUIRED if not (ROOT / name).is_file()]
    if missing:
        raise AssertionError(f"Missing release files: {missing}")
    with (ROOT / "data/benchmarks/pcrawler_research/manifest.json").open(encoding="utf-8") as stream:
        manifest = json.load(stream)
    with (ROOT / "data/benchmarks/pcrawler_research/ground_truth.json").open(encoding="utf-8") as stream:
        json.load(stream)
    if manifest.get("benchmark_version") != "1.0":
        raise AssertionError("Unexpected research benchmark version")
    evidence_files = list((ROOT / "data/raw").glob("**/research_evidence_final.json"))
    if evidence_files:
        evidence = json.loads(evidence_files[0].read_text(encoding="utf-8"))
        if not isinstance(evidence.get("findings"), list):
            raise AssertionError("Existing evidence schema has no findings array")


def check_cli_configuration():
    parser = make_parser()
    args = parser.parse_args(["--output-dir", "data/raw/readiness-placeholder"])
    output, feedback = validate_cli(args)
    if output.exists() or feedback is not None or args.strategy != "bfs" or args.execute_validation:
        raise AssertionError("Unexpected unsafe or non-deterministic CLI defaults")
    for values in [
        ["--output-dir", "data/raw/unsafe", "--target-url", "https://example.com"],
        ["--output-dir", "data/raw/unsafe", "--target-url", "http://user:pass@127.0.0.1:8000/"],
        ["--output-dir", "../outside"]
    ]:
        try:
            validate_cli(parser.parse_args(values))
        except ValueError:
            continue
        raise AssertionError(f"Unsafe CLI configuration accepted: {values}")
    result = subprocess.run([sys.executable, "scripts/run_pcrawler_pipeline.py", "--help"], cwd=ROOT, capture_output=True, text=True, timeout=15)
    if result.returncode or "--execute-validation" not in result.stdout or "loopback fixture" not in result.stdout:
        raise AssertionError("Research CLI help did not complete")


def run_local_smoke():
    owned_server = None
    if not fixture_running():
        owned_server = subprocess.Popen([sys.executable, str(ROOT / "fixtures/app.py")], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if owned_server.poll() is not None:
                raise RuntimeError("Local fixture exited before smoke test")
            if fixture_running():
                break
            time.sleep(0.1)
        else:
            owned_server.terminate()
            owned_server.wait(timeout=5)
            raise RuntimeError("Local fixture did not become ready")
    try:
        with tempfile.TemporaryDirectory(prefix="pcrawler_release_", dir=ROOT / "data/raw") as temporary:
            run_dir = Path(temporary) / "run"
            command = [
                sys.executable, "scripts/run_pcrawler_pipeline.py",
                "--target-url", "http://127.0.0.1:8000/dynamic-panels",
                "--output-dir", str(run_dir), "--strategy", "bfs", "--max-depth", "2",
                "--max-expansions", "4", "--max-states", "8", "--max-findings", "4",
                "--max-llm-calls", "0", "--max-validations", "0", "--max-browser-actions", "30"
            ]
            environment = os.environ.copy()
            for name in ["PCRAWLER_LLM_BASE_URL", "PCRAWLER_LLM_MODEL", "PCRAWLER_LLM_TIMEOUT", "PCRAWLER_LLM_API_KEY"]:
                environment.pop(name, None)
            result = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, text=True, timeout=120)
            if result.returncode:
                raise RuntimeError(f"Deterministic pipeline smoke failed: {result.stderr[-1200:]} {result.stdout[-1200:]}")
            report_path = run_dir / "pipeline_report.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            if report.get("status") != "completed" or report.get("configuration", {}).get("validation_execution_enabled"):
                raise AssertionError("Deterministic pipeline did not complete safely")
            html_path = Path(temporary) / "report.html"
            generate(report_path, html_path)
            content = html_path.read_text(encoding="utf-8")
            if "Research run report" not in content or "default-src 'none'" not in content:
                raise AssertionError("HTML report did not generate correctly")
    finally:
        if owned_server is not None:
            owned_server.terminate()
            try:
                owned_server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                owned_server.kill()
                owned_server.wait()


def main():
    check_files()
    check_cli_configuration()
    run_local_smoke()
    print("release readiness checks passed: deterministic loopback pipeline and offline report verified")


if __name__ == "__main__":
    main()

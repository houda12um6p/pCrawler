"""Allow pure planning helpers to import without enabling any browser execution.

The frozen validation baseline imports two URL/path helpers from crawl_journey,
which eagerly imports Playwright. This isolated import guard supplies only a
function that raises if called. It supplies no observations or model responses.
"""
import importlib.util
import sys
import types


def install_browser_import_guard():
    if 'playwright.sync_api' in sys.modules or importlib.util.find_spec('playwright') is not None:
        return False
    package = types.ModuleType('playwright')
    module = types.ModuleType('playwright.sync_api')

    def unavailable(*args, **kwargs):
        raise RuntimeError('Browser execution is unavailable: supplementary offline import guard is active')

    module.sync_playwright = unavailable
    package.sync_api = module
    sys.modules['playwright'] = package
    sys.modules['playwright.sync_api'] = module
    return True


if __name__ == '__main__':
    import runpy
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    install_browser_import_guard()
    script = sys.argv[1]
    sys.argv = sys.argv[1:]
    runpy.run_path(str(root / script), run_name='__main__')

from contextlib import redirect_stderr
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.orchestrator import stop_owned_process
from scripts.run_pcrawler_pipeline import make_parser, validate_cli, write_interrupted


def rejected(values):
    parser = make_parser()
    try:
        with redirect_stderr(io.StringIO()):
            args = parser.parse_args(values)
    except SystemExit:
        return True
    try:
        validate_cli(args)
    except ValueError:
        return True
    return False


def check():
    parser = make_parser()
    defaults = parser.parse_args(["--output-dir", "data/raw/cli-check-not-created"])
    output, feedback = validate_cli(defaults)
    assert defaults.strategy == "bfs"
    assert not defaults.behavior_analysis_qwen and not defaults.validation_planning_qwen
    assert not defaults.execute_validation and defaults.max_llm_calls == 0
    assert not output.exists() and feedback is None

    invalid = [
        ["--output-dir", "data/raw/cli-invalid", "--target-url", "file:///etc/passwd"],
        ["--output-dir", "data/raw/cli-invalid", "--target-url", "http://example.com/"],
        ["--output-dir", "data/raw/cli-invalid", "--target-url", "http://user:pass@127.0.0.1:8000/"],
        ["--output-dir", "../outside"],
        ["--output-dir", "data/raw/cli-invalid", "--strategy", "agent"],
        ["--output-dir", "data/raw/cli-invalid", "--behavior-analysis-qwen"],
        ["--output-dir", "data/raw/cli-invalid", "--feedback-file", "something.json"],
        ["--output-dir", "data/raw/cli-invalid", "--strategy", "evidence_feedback"],
        ["--output-dir", "data/raw/cli-invalid", "--max-expansions", "0"],
        ["--output-dir", "data/raw/cli-invalid", "--max-states", "-1"]
    ]
    assert all(rejected(values) for values in invalid)

    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary) / "interrupted"
        write_interrupted(directory, "http://127.0.0.1:8000/", "bfs")
        report = json.loads((directory / "pipeline_report.json").read_text(encoding="utf-8"))
        assert report["status"] == "interrupted"
        assert report["stages"][0]["status"] == "interrupted"
        before = (directory / "pipeline_report.json").read_bytes()
        write_interrupted(directory, "http://127.0.0.1:8000/", "bfs")
        assert (directory / "pipeline_report.json").read_bytes() == before

    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    stop_owned_process(process)
    assert process.poll() is not None


if __name__ == "__main__":
    check()
    print("research CLI checks passed")

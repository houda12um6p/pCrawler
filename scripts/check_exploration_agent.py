import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.exploration_agent import load_configuration, request_decision


ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/journey"
OUTPUT_DIRECTORY = ROOT / "data" / "raw" / "exploration_agent"


class MockHandler(BaseHTTPRequestHandler):
    requests = []
    invalid = False
    response_decision = None

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        request = json.loads(self.rfile.read(length))
        MockHandler.requests.append(request)
        decision = MockHandler.response_decision
        if decision is None:
            decision = {
                "selected_candidate_index": 999 if MockHandler.invalid else 0,
                "reason": "Mock selection from the supplied candidates"
            }
        response = {
            "model": "mock-exploration-model",
            "choices": [{
                "message": {
                    "content": json.dumps(decision)
                }
            }],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
        }
        body = json.dumps(response).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def run_crawler(output, environment):
    return subprocess.run(
        [
            sys.executable,
            "scripts/crawl_journey.py",
            "--url",
            URL,
            "--output",
            str(output),
            "--max-depth",
            "2",
            "--max-states",
            "10",
            "--max-expansions",
            "4",
            "--strategy",
            "agent"
        ],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True
    )


def test_response_handling(environment):
    configuration = {
        "base_url": environment["PCRAWLER_LLM_BASE_URL"],
        "model": environment["PCRAWLER_LLM_MODEL"],
        "api_key": "",
        "timeout": 15.0
    }
    candidates = [{
        "index": 0,
        "path": [],
        "last_action_text": "",
        "parent_heading": "",
        "depth": 0,
        "observed_api_methods": [],
        "parent_new_child_states": 0,
        "parent_known_child_states": 0
    }]

    def valid_response(decision):
        MockHandler.response_decision = decision
        return request_decision(configuration, candidates, 1)

    def rejected_response(decision, message):
        MockHandler.response_decision = decision
        try:
            request_decision(configuration, candidates, 1)
        except RuntimeError as error:
            if str(error) != message:
                raise SystemExit(f"Expected {message!r}, received {str(error)!r}")
        else:
            raise SystemExit(f"Response was not rejected: {decision}")

    if valid_response({"selected_candidate_index": 0, "reason": "Short explanation"})["reason"] != "Short explanation":
        raise SystemExit("Valid short reason was not preserved")
    if len(valid_response({"selected_candidate_index": 0, "reason": "x" * 300})["reason"]) != 240:
        raise SystemExit("Valid long reason was not truncated")
    if valid_response({"selected_candidate_index": 0, "reason": "  Padded explanation  "})["reason"] != "Padded explanation":
        raise SystemExit("Whitespace-padded reason was not normalized")

    rejected_response({"selected_candidate_index": 0}, "LLM response is missing reason")
    rejected_response({"selected_candidate_index": 0, "reason": ""}, "LLM response reason is empty")
    rejected_response({"selected_candidate_index": 0, "reason": 1}, "LLM response reason must be a string")
    rejected_response({"selected_candidate_index": 999, "reason": "Invalid index"}, "LLM selected an unavailable candidate index")
    MockHandler.response_decision = None


def test_timeout_configuration(environment):
    original_timeout = os.environ.get("PCRAWLER_LLM_TIMEOUT")
    original_base_url = os.environ.get("PCRAWLER_LLM_BASE_URL")
    original_model = os.environ.get("PCRAWLER_LLM_MODEL")

    try:
        os.environ["PCRAWLER_LLM_BASE_URL"] = environment["PCRAWLER_LLM_BASE_URL"]
        os.environ["PCRAWLER_LLM_MODEL"] = environment["PCRAWLER_LLM_MODEL"]
        os.environ.pop("PCRAWLER_LLM_TIMEOUT", None)

        if load_configuration()["timeout"] != 15.0:
            raise SystemExit("Default LLM timeout is not 15 seconds")

        os.environ["PCRAWLER_LLM_TIMEOUT"] = "60"
        if load_configuration()["timeout"] != 60.0:
            raise SystemExit("Custom LLM timeout was not applied")

        os.environ["PCRAWLER_LLM_TIMEOUT"] = "1.5"
        if load_configuration()["timeout"] != 1.5:
            raise SystemExit("Decimal LLM timeout was not applied")

        for value in ["0", "-1", "invalid", "nan", "inf", "301"]:
            os.environ["PCRAWLER_LLM_TIMEOUT"] = value
            try:
                load_configuration()
            except RuntimeError as error:
                if "PCRAWLER_LLM_TIMEOUT" not in str(error):
                    raise SystemExit("Invalid timeout error was not actionable")
            else:
                raise SystemExit(f"Invalid timeout was accepted: {value}")
    finally:
        if original_timeout is None:
            os.environ.pop("PCRAWLER_LLM_TIMEOUT", None)
        else:
            os.environ["PCRAWLER_LLM_TIMEOUT"] = original_timeout
        if original_base_url is None:
            os.environ.pop("PCRAWLER_LLM_BASE_URL", None)
        else:
            os.environ["PCRAWLER_LLM_BASE_URL"] = original_base_url
        if original_model is None:
            os.environ.pop("PCRAWLER_LLM_MODEL", None)
        else:
            os.environ["PCRAWLER_LLM_MODEL"] = original_model


def main():
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    mock_server = HTTPServer(("127.0.0.1", 0), MockHandler)
    server_thread = threading.Thread(target=mock_server.serve_forever)
    server_thread.start()
    environment = os.environ.copy()
    environment["PCRAWLER_LLM_BASE_URL"] = f"http://127.0.0.1:{mock_server.server_port}/v1"
    environment["PCRAWLER_LLM_MODEL"] = "mock-exploration-model"
    valid_output = OUTPUT_DIRECTORY / "valid_agent.json"
    invalid_output = OUTPUT_DIRECTORY / "invalid_agent.json"

    try:
        test_timeout_configuration(environment)
        test_response_handling(environment)
        MockHandler.invalid = False
        MockHandler.requests = []
        valid_result = run_crawler(valid_output, environment)

        if valid_result.returncode != 0:
            raise SystemExit(valid_result.stderr or valid_result.stdout)

        valid_evidence = json.loads(valid_output.read_text(encoding="utf-8"))

        if not MockHandler.requests or not valid_evidence["agent_decisions"]:
            raise SystemExit("Mock model did not receive agent candidates")
        for request in MockHandler.requests:
            candidate_data = json.loads(request["messages"][1]["content"])["candidates"]

            if not candidate_data or any(
                set(candidate) != {
                    "index",
                    "path",
                    "last_action_text",
                    "parent_heading",
                    "depth",
                    "observed_api_methods",
                    "parent_new_child_states",
                    "parent_known_child_states"
                }
                for candidate in candidate_data
            ):
                raise SystemExit("Mock model received an invalid candidate list")
        if valid_evidence["agent_errors"] or valid_evidence["agent_summary"]["successful_calls"] != len(valid_evidence["agent_decisions"]):
            raise SystemExit("Valid mock decisions were not recorded correctly")
        if valid_evidence["agent_summary"]["model"] != "mock-exploration-model":
            raise SystemExit("Configured model name was not recorded")
        if valid_evidence["summary"]["expansions_attempted"] > valid_evidence["limits"]["max_expansions"]:
            raise SystemExit("Agent crawl exceeded the expansion limit")
        if any(len(state["path"]) > valid_evidence["limits"]["max_depth"] for state in valid_evidence["states"]):
            raise SystemExit("Agent crawl exceeded the depth limit")
        if not any(state["heading"] == "Product Comparison" for state in valid_evidence["states"]):
            raise SystemExit("Agent-selected path did not execute through the crawler")

        for decision in valid_evidence["agent_decisions"]:
            indices = {candidate["index"] for candidate in decision["candidates"]}

            if decision["selected_candidate_index"] not in indices:
                raise SystemExit("Agent selected an unavailable candidate")
            if decision["chosen_path"] not in [candidate["path"] for candidate in decision["candidates"]]:
                raise SystemExit("Agent evidence recorded an unavailable path")
            if decision["model"] != "mock-exploration-model" or decision["prompt_version"] != "exploration-agent-v2":
                raise SystemExit("Agent decision metadata is incomplete")

        MockHandler.invalid = True
        invalid_result = run_crawler(invalid_output, environment)

        if invalid_result.returncode != 0:
            raise SystemExit(invalid_result.stderr or invalid_result.stdout)

        invalid_evidence = json.loads(invalid_output.read_text(encoding="utf-8"))

        if invalid_evidence["summary"]["stop_reason"] != "agent_error" or not invalid_evidence["agent_errors"]:
            raise SystemExit("Invalid agent response was not rejected")
        if invalid_evidence["agent_decisions"]:
            raise SystemExit("Invalid agent response was recorded as a decision")
        if invalid_evidence["summary"]["expansions_attempted"] or invalid_evidence["summary"]["transitions_attempted"]:
            raise SystemExit("Invalid agent response executed a browser action")

        missing_environment = os.environ.copy()
        missing_environment.pop("PCRAWLER_LLM_BASE_URL", None)
        missing_environment.pop("PCRAWLER_LLM_MODEL", None)
        missing_result = run_crawler(OUTPUT_DIRECTORY / "missing_configuration.json", missing_environment)

        if missing_result.returncode == 0 or "PCRAWLER_LLM_BASE_URL" not in (missing_result.stderr + missing_result.stdout):
            raise SystemExit("Missing model configuration did not produce an actionable error")
    finally:
        mock_server.shutdown()
        mock_server.server_close()
        server_thread.join()

    print("Exploration agent check")
    print(f"Mock requests: {len(MockHandler.requests)}")
    print(f"Valid decisions: {len(valid_evidence['agent_decisions'])}")
    print(f"Invalid-response errors: {len(invalid_evidence['agent_errors'])}")
    print(f"Evidence: {OUTPUT_DIRECTORY}")


if __name__ == "__main__":
    main()

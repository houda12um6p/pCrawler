import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "http://127.0.0.1:8000/journey"
ALTERNATE_ORIGIN = "http://127.0.0.1:9002"


class AlternateHandler(BaseHTTPRequestHandler):
    requests = []

    def do_GET(self):
        AlternateHandler.requests.append(self.path)

        if self.path == "/info":
            body = "<!doctype html><h1>Alternate Scope Information</h1>"
        else:
            body = """<!doctype html>
<h1>Alternate Scope Home</h1>
<img src="http://127.0.0.1:8000/default-probe.svg" alt="Blocked default origin">
<a href="/info">Open Information</a>
<button id="openPanel" type="button">Open Panel</button>
<section id="panel" hidden><h1>Alternate Scope Panel</h1></section>
<script>
document.getElementById("openPanel").addEventListener("click", () => {
  document.querySelector("h1").hidden = true;
  document.querySelector("img").hidden = true;
  document.querySelector("a").hidden = true;
  document.getElementById("openPanel").hidden = true;
  document.getElementById("panel").hidden = false;
});
</script>"""

        encoded = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format, *args):
        return


def command(arguments):
    return subprocess.run(
        [sys.executable, "scripts/crawl_journey.py", *arguments],
        cwd=ROOT,
        text=True,
        capture_output=True
    )


def crawl(url, output, origin=None, prefixes=None):
    arguments = [
        "--url", url,
        "--output", output,
        "--max-depth", "2",
        "--max-states", "10",
        "--max-expansions", "10"
    ]

    if origin:
        arguments.extend(["--authorized-origin", origin, "--confirm-authorization"])
    for prefix in prefixes or []:
        arguments.extend(["--allow-link-prefix", prefix])

    result = command(arguments)
    if result.returncode != 0:
        raise SystemExit(result.stderr or result.stdout)

    return json.loads((ROOT / output).read_text(encoding="utf-8"))


def rejected(arguments, message):
    result = command(arguments)

    if result.returncode == 0 or message not in (result.stderr + result.stdout):
        raise SystemExit(f"Unsafe configuration was accepted: {arguments}")


def main():
    default = crawl(DEFAULT_URL, "data/raw/authorized_scope/default.json")

    if default["network_configuration"]["permitted_origin"] != "http://127.0.0.1:8000":
        raise SystemExit("Default local origin changed")
    if default["summary"]["states_discovered"] != 3 or default["summary"]["api_events"] != 1:
        raise SystemExit("Default local crawl changed")

    rejected(["--url", "https://authorized.example", "--dry-run"], "Non-default targets")
    rejected([
        "--url", "https://authorized.example",
        "--authorized-origin", "https://other.example",
        "--confirm-authorization",
        "--dry-run"
    ], "exactly match")
    rejected([
        "--url", "https://authorized.example",
        "--authorized-origin", "https://*.example",
        "--confirm-authorization",
        "--dry-run"
    ], "wildcards")
    rejected([
        "--url", "https://authorized.example",
        "--authorized-origin", "https://authorized.example/path",
        "--confirm-authorization",
        "--dry-run"
    ], "Authorized origin")
    rejected([
        "--url", "http://authorized.example",
        "--authorized-origin", "http://authorized.example",
        "--confirm-authorization",
        "--dry-run"
    ], "HTTPS")
    rejected([
        "--url", "https://user:password@authorized.example",
        "--authorized-origin", "https://authorized.example",
        "--confirm-authorization",
        "--dry-run"
    ], "without credentials")

    dry_output = ROOT / "data/raw/authorized_scope/dry_run.json"
    before = dry_output.read_bytes() if dry_output.exists() else None
    result = command([
        "--url", "https://authorized.example/private?secret=value",
        "--authorized-origin", "https://authorized.example",
        "--confirm-authorization",
        "--dry-run",
        "--output", str(dry_output)
    ])

    if result.returncode != 0 or "https://authorized.example" not in result.stdout or "secret" in result.stdout:
        raise SystemExit("External-style dry run was incorrect")
    if (dry_output.read_bytes() if dry_output.exists() else None) != before:
        raise SystemExit("Dry run created or changed evidence")

    server = HTTPServer(("127.0.0.1", 9002), AlternateHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()

    try:
        alternate = crawl(ALTERNATE_ORIGIN, "data/raw/authorized_scope/alternate.json", ALTERNATE_ORIGIN)
        allowlisted = crawl(
            ALTERNATE_ORIGIN,
            "data/raw/authorized_scope/alternate_allowlisted.json",
            ALTERNATE_ORIGIN,
            ["/info"]
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

    alternate_states = {state["heading"]: state for state in alternate["states"]}
    allowlisted_states = {state["heading"]: state for state in allowlisted["states"]}

    if set(alternate_states) != {"Alternate Scope Home", "Alternate Scope Panel"}:
        raise SystemExit("Alternate local origin crawl did not work")
    if alternate["network_configuration"]["permitted_origin"] != ALTERNATE_ORIGIN:
        raise SystemExit("Alternate local origin was not configured")
    if not any(
        request["reason"] == "origin_not_allowed"
        and request["host"] == "127.0.0.1"
        and request["port"] == 8000
        for request in alternate["blocked_requests"]
    ):
        raise SystemExit("Default origin remained implicitly permitted")
    if any("Open Information" in action for action in alternate_states["Alternate Scope Home"]["buttons"]):
        raise SystemExit("Interaction allowlist was bypassed")
    if "Alternate Scope Information" not in allowlisted_states:
        raise SystemExit("Allowlisted alternate-origin link was not explored")
    if allowlisted["allowed_link_prefixes"] != ["/info"]:
        raise SystemExit("Alternate-origin link allowlist was not preserved")
    if alternate["summary"]["expansions_attempted"] > alternate["limits"]["max_expansions"]:
        raise SystemExit("Alternate crawl exceeded its budget")

    print("Authorized scope check")
    print(f"Default states: {default['summary']['states_discovered']}")
    print(f"Alternate states: {alternate['summary']['states_discovered']}")
    print(f"Alternate blocked default-origin requests: {len(alternate['blocked_requests'])}")
    print("External-style dry run: passed")


if __name__ == "__main__":
    main()

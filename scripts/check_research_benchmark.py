import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/benchmarks/pcrawler_research"
SUPPORTED = {"HTMLCanvasElement.prototype.toDataURL", "CanvasRenderingContext2D.prototype.getImageData", "WebGLRenderingContext.prototype.getParameter", "WebGLRenderingContext.prototype.readPixels"}


def main():
    manifest = json.loads((BASE / "manifest.json").read_text(encoding="utf-8"))
    labels = json.loads((BASE / "ground_truth.json").read_text(encoding="utf-8"))
    ids = []
    routes = {}
    for split in ("development", "held_out"):
        scenarios = manifest.get(split)
        assert isinstance(scenarios, list) and scenarios
        assert set(labels.get(split, {})) == {item["scenario_id"] for item in scenarios}
        for item in scenarios:
            assert re.fullmatch(r"[a-z0-9_]+", item["scenario_id"])
            assert item["scenario_id"] not in ids
            ids.append(item["scenario_id"])
            assert item["route"].startswith("/") and item["route"].count("/") == 1
            assert (ROOT / "fixtures/templates" / f"{item['route'].strip('/').replace('-', '_')}.html").exists() or item["route"] in {"/research-store", "/validator-navigation"}
            assert item["max_expansions"] > 0 and item["max_states"] > 0
            assert item["route"] not in routes
            routes[item["route"]] = split
            for target in labels[split][item["scenario_id"]].get("targets", []):
                assert target["api"] in SUPPORTED
                assert isinstance(target["path"], list) and all(isinstance(action, str) for action in target["path"])
                assert target["context"] in {"action_associated", "initial_load", "navigation_load", "inconclusive"}
                assert target["purpose"].startswith("constructed_")
                template = ROOT / "fixtures/templates" / f"{item['route'].strip('/').replace('-', '_')}.html"
                if item["route"] == "/research-store":
                    template = ROOT / "fixtures/templates/research_store.html"
                if item["route"] == "/validator-navigation":
                    template = ROOT / "fixtures/templates/validator_navigation.html"
                source = template.read_text(encoding="utf-8")
                assert target["api"].rsplit(".", 1)[-1].replace("prototype", "") in source
                for action in target["path"]:
                    identifier = action.removeprefix("button-name:").removeprefix("tab:").removeprefix("details:")
                    assert identifier in source or action.startswith("link:")
    serialized = json.dumps(manifest)
    assert "purpose" not in serialized and "expected_api" not in serialized and "ground_truth" not in serialized
    assert len(ids) >= 10
    print(f"research benchmark integrity passed: {len(ids)} routes, {len(manifest['development'])} development, {len(manifest['held_out'])} held-out")


if __name__ == "__main__":
    main()

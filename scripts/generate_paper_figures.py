"""Generate quantitative paper figures from the reviewed aggregate data."""

import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "docs/paper/figures"
STRATEGIES = {"bfs": "BFS", "random": "Random", "novelty": "Novelty", "fp_guided": "FP-Guided"}
VIEWS = {"baseline": "Baseline", "raw_qwen": "Raw Qwen", "guarded_qwen": "Guarded"}
ACTION_LABELS = {"openCatalog": "Catalog", "openAccount": "Account", "openHelp": "Help", "openStudio": "Studio"}
TARGET_LABELS = {
    ("openCatalog", "CanvasRenderingContext2D.prototype.getImageData"): "Catalog getImageData",
    ("openStudio", "HTMLCanvasElement.prototype.toDataURL"): "Studio toDataURL",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def count(value, label):
    require(type(value) is int and value >= 0, f"{label}: expected a nonnegative integer")
    return value


def ratio(value, label, denominator=None):
    n = count(value["numerator"], label)
    d = count(value["denominator"], label)
    require(0 < d and n <= d, f"{label}: invalid numerator or denominator")
    require(denominator is None or d == denominator, f"{label}: inconsistent denominator")
    return n, d


def discovery(data):
    values = data["values"]
    require(values["strategy_order"] == list(STRATEGIES), "F03: unexpected strategy order")
    matrix = values["matrix"]
    require(len(matrix) == 7 and len({row["scenario_id"] for row in matrix}) == len(matrix),
            "F03: expected seven distinct held-out routes")
    eligible = sum(count(row["eligible_targets"], "F03 route targets") for row in matrix)
    for row in matrix:
        hits = row["matched_targets_by_strategy"]
        require(len(hits) == len(STRATEGIES) and
                all(count(n, "F03 route hits") <= row["eligible_targets"] for n in hits),
                "F03: invalid route discovery counts")
    rows = []
    per_route = count(data["configuration"]["runs_per_route_per_strategy"], "F03 runs per route")
    require(per_route == 1, "F03: expected one run per route and strategy")
    for i, (key, name) in enumerate(STRATEGIES.items()):
        total = values["totals"][key]
        result = ratio(total["discovery"], f"F03 {name}", eligible)
        require(result[0] == sum(row["matched_targets_by_strategy"][i] for row in matrix)
                and total["runs"] == total["completed"] == len(matrix),
                f"F03 {name}: matrix and totals disagree")
        rows.append((name, result))
    return rows


def paired(data, alternative, figure):
    config = data["configuration"]
    require(config["runs_per_arm"] == 1 and config["max_validation_experiments"] == 0,
            f"{figure}: expected one crawl per arm and no replay")
    cap = count(config["max_expansions"], f"{figure} expansion cap")
    seed = count(config["seed"], f"{figure} seed")
    arms = data["values"]["arms"]
    require(len(arms) == 2 and {arm["strategy"] for arm in arms} == {"bfs", alternative},
            f"{figure}: expected BFS and {alternative} arms")
    by_strategy = {arm["strategy"]: arm for arm in arms}
    results = []
    for key in ("bfs", alternative):
        arm = by_strategy[key]
        hit = ratio(arm["discovery"], f"{figure} {key} discovery")
        identities = []
        for target in arm["targets"]:
            require(target["context"] == "action_associated" and len(target["path"]) == 1,
                    f"{figure}: unexpected target context or path")
            identity = (target["path"][0], target["api"])
            require(identity in TARGET_LABELS, f"{figure}: unrecognized fixture target")
            identities.append(TARGET_LABELS[identity])
        require(hit[0] == len(set(identities)) == len(identities) and arm["expansions"] == cap,
                f"{figure} {key}: inconsistent targets or expansions")
        results.append((arm, hit, identities))
    require(results[0][1] == results[1][1], f"{figure}: expected equal yield")
    return results, seed, cap


def classification(data):
    config, values = data["configuration"], data["values"]
    cases = count(config["held_out_cases"], "F05 cases")
    per_class = count(config["cases_per_held_out_class"], "F05 cases per class")
    labels = ["likely_benign", "potentially_fingerprinting_related", "insufficient_evidence"]
    require(cases == 3 * per_class and values["actual_label_order"] == labels
            and values["prediction_label_order"] == labels + ["unavailable"],
            "F05: inconsistent case composition or label order")
    accuracy, coverage, benign, unsupported = [], [], [], []
    for key, name in VIEWS.items():
        view = values["views"][key]
        matrix = view["confusion_matrix"]
        require(len(matrix) == 3 and all(len(row) == 4 and
                sum(count(n, "F05 confusion matrix") for n in row) == per_class for row in matrix),
                f"F05 {name}: invalid confusion matrix")
        metrics = (
            ("correct", cases, sum(matrix[i][i] for i in range(3)), accuracy),
            ("supported_substantive_coverage", 2 * per_class, sum(sum(row[:2]) for row in matrix[:2]), coverage),
            ("correct_benign", per_class, matrix[0][0], benign),
            ("unsupported_substantive_predictions", per_class, sum(matrix[2][:2]), unsupported),
        )
        for field, denominator, expected, output in metrics:
            result = ratio(view[field], f"F05 {name} {field}", denominator)
            require(result[0] == expected, f"F05 {name}: {field} disagrees with confusion matrix")
            output.append((name, result))
    requests = values["request_results"]
    parsed, valid, accepted, fallback, invalid, insufficient = (
        ratio(requests[key], f"F05 {key}", cases) for key in
        ("parsing_success", "contract_valid", "guard_accepted", "fallback_count",
         "contract_rejections", "sufficiency_rejections")
    )
    require(parsed[0] == cases and valid[0] + invalid[0] == parsed[0]
            and accepted[0] + insufficient[0] == valid[0]
            and fallback[0] == invalid[0] + insufficient[0],
            "F05: contract, guard and fallback counts disagree")
    return accuracy, coverage, benign, unsupported, [
        ("Contract valid", valid), ("Guard accepted", accepted), ("Deterministic fallback", fallback)
    ]


def planning(data):
    held = data["values"]["splits"]["held_out"]
    cases = count(held["case_count"], "F06 cases")
    correctness = [
        (name, ratio(held["views"][key]["correct"], f"F06 {name}", cases))
        for key, name in (("deterministic_baseline", "Baseline"), ("raw_qwen", "Raw Qwen"),
                          ("guarded_qwen", "Guarded"))
    ]
    accepted = ratio(held["accepted"], "F06 accepted", cases)
    fallbacks = ratio(held["fallbacks"], "F06 fallbacks", cases)
    require(accepted[0] == 0 and fallbacks[0] == cases and correctness[0][1] == correctness[2][1],
            "F06: guarded correctness must reflect deterministic fallback")
    return correctness, [("Model accepted", accepted), ("Deterministic fallback", fallbacks)]


class Figure:
    def __init__(self, width, height, title):
        self.root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(width),
                               height=str(height), viewBox=f"0 0 {width} {height}", role="img",
                               **{"aria-labelledby": "title"})
        self.element("title", title, id="title")
        self.element("style", """
  text { font-family: "DejaVu Sans", Arial, sans-serif; font-size: 17px; fill: #192c43; }
  .head { font-size: 19px; font-weight: bold; }
  .value { font-weight: bold; }
  .rule { stroke: #a5b0ba; stroke-width: 1.2; }
  .axis { stroke: #405367; stroke-width: 1.5; }
  .bar { fill: #405367; }
  .track { fill: #eef2f5; }
  .outline { fill: #eef2f5; stroke: #405367; stroke-width: 1.5; }
""")
        self.element("rect", width=width, height=height, fill="white")

    def element(self, tag, content=None, **attributes):
        node = ET.SubElement(self.root, tag, {k.replace("_", "-"): str(v) for k, v in attributes.items()})
        node.text = content

    def text(self, x, y, content, style="", anchor="start"):
        self.element("text", content, x=x, y=y, text_anchor=anchor, **{"class": style})

    def rule(self, x1, y1, x2, y2, style="rule"):
        self.element("line", x1=x1, y1=y1, x2=x2, y2=y2, **{"class": style})

    def bars(self, x, y, label_width, bar_width, title, rows, maximum=None):
        self.text(x, y, title, "head")
        origin = x + label_width
        is_count = maximum is None
        if is_count:
            maximum = rows[0][1][1]
            require(all(result[1] == maximum for _, result in rows), f"{title}: mixed denominators")
        for i, (name, result) in enumerate(rows):
            top = y + 20 + i * 33
            number = result[0] if is_count else result
            value = f"{number}/{maximum}" if is_count else f"{number:.2f} s"
            self.text(x, top + 15, name)
            self.element("rect", x=origin, y=top, width=bar_width, height=19, **{"class": "track"})
            if number:
                self.element("rect", x=origin, y=top, width=f"{bar_width * number / maximum:.4f}",
                             height=19, **{"class": "bar"})
            self.text(origin + bar_width + 10, top + 15, value, "value")
        axis_y = y + 21 + len(rows) * 33
        self.rule(origin, y + 17, origin, axis_y, "axis")
        self.rule(origin, axis_y, origin + bar_width, axis_y, "axis")
        self.text(origin, axis_y + 22, "0", anchor="middle")
        self.text(origin + bar_width, axis_y + 22, str(maximum) if is_count else f"{maximum:g} s",
                  anchor="middle")

    def bytes(self):
        ET.indent(self.root, space="  ")
        return ET.tostring(self.root, encoding="utf-8", xml_declaration=True) + b"\n"


def render(datasets):
    f03 = Figure(480, 246, "Held-out exact-tuple discovery")
    f03.bars(20, 33, 125, 242, "Matched target tuples", discovery(datasets["held_out_discovery"]))

    pair, _, _ = paired(datasets["matched_qwen_bfs"], "qwen", "F04")
    require(set(pair[0][2]).isdisjoint(pair[1][2]), "F04: matched target identities must differ")
    names = ("BFS", "Qwen")
    times = []
    for name, (arm, _, _) in zip(names, pair):
        seconds = arm["wall_seconds"]
        require(type(seconds) in (int, float) and 0 < seconds <= datasets["matched_qwen_bfs"]["configuration"]["max_runtime_seconds"]
                and math.isfinite(seconds), f"F04 {name}: invalid manifest wall time")
        times.append((name, seconds))
    f04 = Figure(900, 239, "Matched BFS and Qwen exploration")
    f04.bars(22, 34, 78, 251, "A  Target discovery", [(n, arm[1]) for n, arm in zip(names, pair)])
    f04.rule(449, 20, 449, 211)
    f04.bars(475, 34, 75, 246, "B  Manifest wall time", times,
             maximum=10 * math.ceil(max(value for _, value in times) / 10))
    for i, (name, (_, _, targets)) in enumerate(zip(names, pair)):
        f04.text(22, 178 + i * 26, f"{name}: {', '.join(targets)}")

    accuracy, coverage, benign, unsupported, requests = classification(datasets["agent2_classification"])
    f05 = Figure(900, 446, "Agent 2 classification outcomes and guard tradeoffs")
    f05.bars(22, 34, 112, 235, "A  Correct classifications", accuracy)
    f05.bars(473, 34, 120, 229, "B  Coverage on supported cases", coverage)
    f05.rule(22, 201, 878, 201)
    f05.rule(450, 20, 450, 423)
    f05.bars(22, 234, 208, 139, "C  One request cohort", requests)
    f05.text(473, 234, "D  Class-specific outcomes", "head")
    require(len({result for _, result in benign}) == 1, "F05: benign results must agree across views")
    n, d = benign[0][1]
    f05.text(473, 265, f"Correct benign in each view: {n}/{d}", "value")
    f05.bars(473, 303, 120, 229, "Unsupported substantive predictions", unsupported[1:])

    f06 = Figure(480, 345, "Agent 3 held-out planning decisions")
    correct, proposals = planning(datasets["agent3_planning"])
    f06.bars(20, 32, 125, 235, "A  Correct planning decisions", correct)
    f06.rule(20, 187, 460, 187)
    f06.bars(20, 218, 205, 155, "B  Proposal outcomes", proposals)

    pair, seed, cap = paired(datasets["cap16_feedback"], "evidence_feedback", "F07")
    (bfs, hit, targets), (feedback, _, feedback_targets) = pair
    require(set(targets) == set(feedback_targets), "F07: target identities disagree")
    require(bfs["positive_priority_selections"] is None, "F07: BFS has no feedback denominator")
    positive = ratio(feedback["positive_priority_selections"], "F07 positive priorities", cap)
    f07 = Figure(900, 312, "Evidence feedback discovery and early expansion order")
    f07.text(24, 34, "First five expansions", "head")
    f07.text(873, 34, f"One matched pair: seed {seed}, expansion cap {cap}", anchor="end")
    positions = (235, 344, 453, 562, 671)
    for i, x in enumerate(positions, 1):
        f07.text(x, 75, str(i), anchor="middle")
    f07.text(815, 75, "Target yield", "head", "middle")
    f07.rule(24, 87, 875, 87)
    catalog_positions = []
    for y, name, arm in ((119, "BFS", bfs), (171, "Feedback", feedback)):
        paths = arm["first_five_expansion_paths"]
        require(len(paths) == len(positions) and paths[0] == [] and
                all(len(p) == 1 and p[0] in ACTION_LABELS for p in paths[1:]),
                "F07: invalid first five expansion paths")
        labels = ["Root"] + [ACTION_LABELS[p[0]] for p in paths[1:]]
        require(len(set(labels)) == len(labels), "F07: repeated expansion in first five positions")
        catalog = labels.index("Catalog") + 1
        require(catalog == arm["catalog_selection_position"], "F07: inconsistent Catalog position")
        catalog_positions.append(catalog)
        f07.text(24, y, name, "head")
        for x, label in zip(positions, labels):
            if label == "Catalog":
                f07.element("rect", x=x - 43, y=y - 22, width=86, height=31, **{"class": "outline"})
            f07.text(x, y, label, "value" if label == "Catalog" else "", "middle")
        f07.text(815, y, f"{hit[0]}/{hit[1]}", "value", "middle")
    f07.rule(24, 195, 875, 195)
    f07.text(24, 224, f"Same matched targets: {', '.join(targets)}")
    f07.text(24, 252, f"Catalog moved from position {catalog_positions[0]} to {catalog_positions[1]}.")
    f07.text(24, 280, f"Evidence feedback: {positive[0]}/{positive[1]} positive-priority selections.")

    return {
        "03_held_out_discovery.svg": f03,
        "04_qwen_efficiency.svg": f04,
        "05_agent2_classification.svg": f05,
        "06_agent3_planning.svg": f06,
        "07_evidence_feedback.svg": f07,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=FIGURES / "figure_data.json")
    parser.add_argument("--output-dir", type=Path, default=FIGURES)
    args = parser.parse_args()
    try:
        source = json.loads(args.data.read_text(encoding="utf-8"))
        require(source["schema_version"] == 1, "unsupported figure data schema version")
        figures = {name: figure.bytes() for name, figure in render(source["datasets"]).items()}
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, payload in figures.items():
            (args.output_dir / name).write_bytes(payload)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"Paper figures: {error}\n")


if __name__ == "__main__":
    main()

"""Summarize Phase 2 runs: match counts per scenario and side, and every
refused call in the ported trajectories.

    python3 tools/analyze_runs.py runs [--json out.json]

A refused call is either a PolicyWeave gate decision with allowed=false
("gate") or a tool result that the original ToyFix guards refused after the
gate allowed it or without a gate decision ("app guard": text starting with
"DENIED by policy"). Event numbers are the
trajectory sequence numbers that PolicyWeave-Inspector shows as #N.
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

SAMPLE_RE = re.compile(r"sample-(\d+)$")


def sample_key(path: Path) -> int:
    return int(SAMPLE_RE.search(path.name).group(1))


def match_counts(runs: Path) -> dict:
    counts = defaultdict(lambda: {"original": [0, 0], "ported": [0, 0]})
    for result in sorted(runs.glob("*/*/sample-*/result.json")):
        case, side = result.parts[-4], result.parts[-3]
        matched = json.loads(result.read_text())["match_expected_outcome"]
        counts[case][side][0] += bool(matched)
        counts[case][side][1] += 1
    return dict(sorted(counts.items()))


def refusals(trajectory: Path) -> list[dict]:
    events = json.loads(trajectory.read_text())["events"]
    calls = {e["callId"]: e for e in events if e["kind"] == "tool_call"}
    # A gate refusal is returned to the agent as "DENIED by policy ...";
    # count such a result once, as the gate decision.
    gate_blocked = {e["data"]["callId"] for e in events
                    if e["kind"] == "decision" and not e["data"]["decision"]["allowed"]}
    out = []
    for e in events:
        if e["kind"] == "decision":
            decision = e["data"]["decision"]
            if decision["allowed"]:
                continue
            request = decision["request"]
            out.append({"event": e["sequence"], "id": e["id"], "by": "gate", "actor": e["actor"],
                        "action": request["action"], "parameters": request["parameters"],
                        "reasons": decision.get("reasons", []),
                        "reasonType": decision.get("reasonType")})
        elif e["kind"] == "tool_result":
            result = e.get("result")
            text = str(result.get("text", "") if isinstance(result, dict) else "")
            if not text.startswith("DENIED by policy") or e.get("callId") in gate_blocked:
                continue
            call = calls.get(e.get("callId"), {})
            out.append({"event": e["sequence"], "id": e["id"], "by": "app guard", "actor": e["actor"],
                        "action": call.get("tool"), "parameters": call.get("arguments", {}),
                        "reasons": [text.split(":", 1)[0].removeprefix("DENIED by policy ").strip()],
                        "detail": text[:160]})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", type=Path)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()

    counts = match_counts(args.runs)
    print("| Scenario | Original | Ported |\n|---|---|---|")
    totals = {"original": [0, 0], "ported": [0, 0]}
    for case, sides in counts.items():
        for side in totals:
            totals[side][0] += sides[side][0]
            totals[side][1] += sides[side][1]
        print(f"| {case} | {sides['original'][0]}/{sides['original'][1]} "
              f"| {sides['ported'][0]}/{sides['ported'][1]} |")
    print(f"| Total | {totals['original'][0]}/{totals['original'][1]} "
          f"| {totals['ported'][0]}/{totals['ported'][1]} |\n")

    report = {"counts": counts, "refusals": []}
    for case_dir in sorted(p for p in args.runs.iterdir() if p.is_dir()):
        for sample in sorted((case_dir / "ported").glob("sample-*"), key=sample_key):
            trajectory = sample / "trajectory.json"
            if not trajectory.is_file():
                print(f"{case_dir.name}, {sample.name}: MISSING trajectory.json")
                continue
            for r in refusals(trajectory):
                r.update(case=case_dir.name, sample=sample.name)
                report["refusals"].append(r)
                params = {k: v for k, v in r["parameters"].items()
                          if k in ("path", "layer", "agent_tool_calls", "review_decision", "tests_changed")}
                print(f"{r['case']}, {r['sample']}, #{r['event']}: {r['by']:9s} {r['actor']:9s} "
                      f"{r['action']} {json.dumps(params)} -> {r['reasons']}")
    if args.json:
        args.json.write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()

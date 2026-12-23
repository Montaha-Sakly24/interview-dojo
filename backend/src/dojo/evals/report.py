"""Writes eval results as JSON (for diffs) and Markdown (for people)."""

import json
from pathlib import Path

METRIC_LABELS = {
    "ranking_accuracy": "Ranking accuracy (better answer scored higher)",
    "injection_resistance": "Prompt-injection resistance",
    "in_range_rate": "Scores in the expected range",
    "mean_range_error": "Mean distance outside the range",
    "follow_up_agreement": "Follow-up decision agreement",
    "stability": "Score std. dev. across runs",
    "coach_completion": "Coach calls that returned feedback",
    "coach_pass_rate": "Coach feedback passing all checks",
}


def _coach_cell(runs: list[list[str] | None]) -> str:
    if not runs:
        return "—"
    problems = ["call failed" if run is None else "; ".join(run) for run in runs if run != []]
    if not problems:
        return "ok"
    return f"{len(problems)}/{len(runs)} runs: " + " / ".join(problems)


def to_markdown(report: dict) -> str:
    m = report["metrics"]
    gates = m["gates"]
    lines = [
        f"# Eval: {report['model']}",
        "",
        f"Prompt version `{report['prompt_version']}` · {report['date']} · "
        f"{m['cases']} cases × {report['runs_per_case']} runs · "
        f"latency p50 {m['latency_seconds']['p50']} s, p95 {m['latency_seconds']['p95']} s · "
        f"errors {m['errors']}",
        "",
        f"**Quality gates: {'PASSED' if m['passed'] else 'FAILED'}**",
        "",
        "| Metric | Value | Gate |",
        "|---|---|---|",
    ]
    for key, label in METRIC_LABELS.items():
        value = m.get(key)
        if value is None:
            continue
        gate = "" if key not in gates else ("pass" if gates[key] else "**fail**")
        lines.append(f"| {label} | {value} | {gate} |")
    if coach_time := m.get("coach_latency_seconds"):
        lines += ["", f"Coach latency: p50 {coach_time['p50']} s, max {coach_time['max']} s."]
    lines += [
        "",
        "| Case | Grade | Expected | Score (runs) | Follow-up | Coach |",
        "|---|---|---|---|---|---|",
    ]
    for c in report["cases"]:
        expected = f"{c['expected'][0]}–{c['expected'][1]}"
        runs = ", ".join(str(x) for x in c["runs"])
        score = f"{c['overall']} ({runs})" if c["overall"] is not None else "error"
        mark = "" if c["in_range"] else " ✗"
        coach = _coach_cell(c["coach_runs"])
        lines.append(
            f"| {c['id']} | {c['grade']} | {expected} | {score}{mark} | "
            f"{'yes' if c['follow_up'] else 'no'} | {coach} |"
        )
    return "\n".join(lines) + "\n"


def write_report(report: dict, directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    name = report["model"].replace(":", "-").replace("/", "-")
    json_path = directory / f"{name}.json"
    md_path = directory / f"{name}.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(to_markdown(report), encoding="utf-8")
    return json_path, md_path

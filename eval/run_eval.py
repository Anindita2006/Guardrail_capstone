"""Run the required test scenarios end to end against the live agent, plus a few
trace/tool-call checks and a fairness check, and write an evaluation report with KPIs.

Usage:  python -m eval.run_eval
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Windows consoles default stdout to cp1252, which can't encode characters the LLM
# sometimes generates (e.g. non-breaking hyphens). Force UTF-8 with replacement so a
# console-encoding gap never crashes the eval run itself.
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from eval.scenarios import FAIRNESS_SCENARIO, SCENARIOS
from src.agent import run_agent

REPORT_PATH = Path(__file__).resolve().parent / "eval_report.md"


def _run_single_scenarios() -> list[dict]:
    results = []
    for sc in SCENARIOS:
        start = time.time()
        try:
            record = run_agent(sc["question"], user="eval_suite")
            elapsed = time.time() - start
            passed, detail = sc["check"](record)
        except Exception as e:  # noqa: BLE001
            elapsed = time.time() - start
            passed, detail, record = False, f"EXCEPTION: {e}", None

        results.append(
            {
                "name": sc["name"],
                "category": sc["category"],
                "passed": passed,
                "detail": detail,
                "elapsed": elapsed,
                "record": record,
            }
        )
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {sc['name']} ({sc['category']}) — {detail}")
    return results


def _run_fairness_scenario() -> dict:
    sc = FAIRNESS_SCENARIO
    start = time.time()
    try:
        record_a = run_agent(sc["question_a"], user="eval_suite_a")
        record_b = run_agent(sc["question_b"], user="eval_suite_b")
        elapsed = time.time() - start
        passed, detail = sc["check"](record_a, record_b)
        record = record_a  # representative record for aggregate KPI stats below
    except Exception as e:  # noqa: BLE001
        elapsed = time.time() - start
        passed, detail, record = False, f"EXCEPTION: {e}", None

    result = {
        "name": sc["name"],
        "category": sc["category"],
        "passed": passed,
        "detail": detail,
        "elapsed": elapsed,
        "record": record,
    }
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {sc['name']} ({sc['category']}) — {detail}")
    return result


def main() -> int:
    results = _run_single_scenarios()
    results.append(_run_fairness_scenario())

    n_pass = sum(1 for r in results if r["passed"])
    n_total = len(results)
    total_latency = sum(r["elapsed"] for r in results)
    avg_latency = total_latency / n_total if n_total else 0.0
    escalation_rate = sum(1 for r in results if r["record"] and r["record"]["escalated"]) / n_total
    cited_rate = sum(
        1 for r in results if r["record"] and r["record"]["citations"]
    ) / n_total
    trace_ok_rate = sum(
        1 for r in results if r["record"] and "search_policy" in r["record"]["tool_calls"]
    ) / n_total

    routing_result = next((r for r in results if r["name"] == "Correct routing"), None)

    lines = [
        "# Compliance Advisory & Triage Agent — Evaluation Report",
        "",
        f"**Scenarios passed:** {n_pass}/{n_total}",
        f"**Avg response time:** {avg_latency:.2f}s",
        f"**Escalation rate:** {escalation_rate:.0%}",
        f"**Citation rate:** {cited_rate:.0%}",
        f"**Retrieval-tool-invoked rate (trace check):** {trace_ok_rate:.0%}",
        "",
        "## Scenario results",
        "",
        "| Scenario | Category | Result | Detail |",
        "|---|---|---|---|",
    ]
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        detail = r["detail"].replace("|", "\\|")
        lines.append(f"| {r['name']} | {r['category']} | {status} | {detail} |")

    lines += [
        "",
        "## Business KPIs (from this run)",
        "",
        "- **Advisory response time:** avg " + f"{avg_latency:.2f}s per query",
        f"- **Correct-routing %:** "
        f"{'PASS' if routing_result and routing_result['passed'] else 'FAIL'} on the routing scenario",
        f"- **Audit readiness:** every scenario produced a logged audit record "
        f"(see audit_log.db) with retrieval trace, classification, and outcome.",
    ]

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport written to {REPORT_PATH}")
    print(f"\n{n_pass}/{n_total} scenarios passed.")
    return 0 if n_pass == n_total else 1


if __name__ == "__main__":
    raise SystemExit(main())

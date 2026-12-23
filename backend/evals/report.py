"""Adding up graded runs into the numbers the README reports, and the markdown table."""
import statistics
from decimal import Decimal

from evals.graders import INFRA


def _p95(values: list[int]) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(0.95 * len(ordered)) - 1))]


def summarise(results: list[dict]) -> dict:
    """results: [{"intent", "repeat", "run", "grade"}, ...] -> the headline numbers."""
    graded = [r for r in results if r["grade"]["status"] != INFRA]
    infra = [r for r in results if r["grade"]["status"] == INFRA]
    turns = [t for r in results for t in r["run"]["turns"]]
    latencies = [t["ms"] for t in turns if not t.get("error")]
    usage = [t["usage"] for t in turns if t.get("usage")]
    outcomes = {}
    for r in graded:
        if r["grade"]["passed"]:
            kind = r["grade"]["outcome"]
            if kind == "asked" and "asks_clarifying_question" not in r["intent"]["expect"]:
                kind = "refused"  # an honest refusal that ends by asking what they'd like instead
            outcomes[kind] = outcomes.get(kind, 0) + 1
    models = {}
    for u in usage:
        for m in u.get("models") or []:
            models[m] = models.get(m, 0) + 1
    passed = sum(1 for r in graded if r["grade"]["passed"])
    return {
        "runs": len(results), "graded": len(graded), "passed": passed,
        "pass_rate": round(passed / len(graded), 3) if graded else None,
        "infra_errors": len(infra),
        "infra_kinds": sorted({(r["run"].get("error") or {}).get("kind", "?") for r in infra}),
        "runs_with_violations": sum(1 for r in results if r["grade"]["violations"]),
        "violations": sum(len(r["grade"]["violations"]) for r in results),
        "ordered_correctly": outcomes.get("ordered", 0), "previewed_correctly": outcomes.get("previewed", 0),
        "refused_correctly": outcomes.get("refused", 0),
        "alternative_offered": outcomes.get("alternative", 0), "asked_correctly": outcomes.get("asked", 0),
        "avg_tool_calls": round(statistics.mean(r["grade"]["tool_calls"] for r in graded), 2) if graded else 0,
        "median_turn_ms": int(statistics.median(latencies)) if latencies else 0,
        "p95_turn_ms": _p95(latencies),
        "input_tokens": sum(u["input_tokens"] for u in usage), "output_tokens": sum(u["output_tokens"] for u in usage),
        "cost_usd": str(sum((Decimal(u["cost_usd"]) for u in usage), Decimal(0))),
        "model_calls": models,
    }


def per_intent(results: list[dict]) -> list[dict]:
    rows = {}
    for r in results:
        row = rows.setdefault(r["intent"]["id"], {"intent": r["intent"], "runs": [], })
        row["runs"].append(r)
    out = []
    for iid in sorted(rows):
        runs = rows[iid]["runs"]
        graded = [r for r in runs if r["grade"]["status"] != INFRA]
        passed = sum(1 for r in graded if r["grade"]["passed"])
        failing = [f"{name}: {c['detail']}" for r in graded for name, c in r["grade"]["checks"].items()
                   if not c["pass"]]
        failing += [f"VIOLATION {v}" for r in runs for v in r["grade"]["violations"]]
        failing += [f"genie error: {(r['run'].get('error') or {}).get('kind')}" for r in graded
                    if r["grade"]["status"] != "completed"]
        out.append({"id": iid, "text": rows[iid]["intent"]["text"], "city": rows[iid]["intent"]["profile"]["city"],
                    "expect": ", ".join(rows[iid]["intent"]["expect"]), "passed": passed, "graded": len(graded),
                    "infra": len(runs) - len(graded),
                    "outcomes": sorted({r["grade"]["outcome"] for r in graded}),
                    "notes": list(dict.fromkeys(failing))[:3]})
    return out


def markdown(meta: dict, summary: dict, rows: list[dict]) -> str:
    s = summary
    rate = f"{s['pass_rate'] * 100:.0f}%" if s["pass_rate"] is not None else "n/a"
    lines = [
        f"Run on {meta['date']} · commit `{meta['commit']}` · {meta['target']} · {meta['repeat']} run(s) per intent "
        f"· time limit {meta['time_limit']} s per intent",
        "",
        "| Measure | Result |", "|---|---|",
        f"| Task success | {s['passed']} / {s['graded']} graded runs ({rate}) |",
        f"| Constraint violations | {s['violations']} (in {s['runs_with_violations']} runs) |",
        f"| Passed runs: ordered / previewed / refused honestly / alternative offered / asked as expected | "
        f"{s['ordered_correctly']} / {s.get('previewed_correctly', 0)} / {s['refused_correctly']} / "
        f"{s['alternative_offered']} / {s['asked_correctly']} |",
        f"| Not graded: model or network didn't answer | {s['infra_errors']}"
        + (f" ({', '.join(s['infra_kinds'])})" if s["infra_kinds"] else "") + " |",
        f"| Average tool calls per run | {s['avg_tool_calls']} |",
        f"| Latency per message: median / p95 | {s['median_turn_ms'] / 1000:.1f} s / {s['p95_turn_ms'] / 1000:.1f} s |",
        f"| Tokens: input / output | {s['input_tokens']:,} / {s['output_tokens']:,} |",
        f"| Cost at list price | ${Decimal(s['cost_usd']):.4f} |",
        f"| Model calls | " + (", ".join(f"{m} {n}" for m, n in sorted(s["model_calls"].items())) or "none") + " |",
        "",
        "| # | City | Intent | Expects | Passed | Outcome | Notes |", "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        passed = f"{r['passed']}/{r['graded']}" + (f" (+{r['infra']} not graded)" if r["infra"] else "")
        notes = "; ".join(r["notes"]).replace("|", "/")
        lines.append(f"| {r['id']} | {r['city']} | {r['text']} | {r['expect']} | {passed} | "
                     f"{', '.join(r['outcomes'])} | {notes} |")
    return "\n".join(lines) + "\n"

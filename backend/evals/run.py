"""Run the Genie evals.  From backend/:

    python -m evals.run                      all 40 intents, once, on a throwaway local copy of the app
    python -m evals.run --only 1,4,5         just these intents
    python -m evals.run --repeat 3           each intent 3 times; the report gives pass rates
    python -m evals.run --base-url https://... --only 1   against a running site, with eval tokens
    python -m evals.run --resume evals/results/<file>.json   finish a stopped run (redoes infra errors)
    python -m evals.run --readme             also put the results table in the README
    python -m evals.run --set hinglish       the 5 Hinglish intents (hinglish.json), reported apart

Each run records the date, the commit, the models that answered each message and the time limit per
intent. Results go to evals/results/<date-time>.json (every message and step) and evals/results/latest.md
(Hinglish: hinglish-<date-time>.json, latest-hinglish.md, and its own README section).
"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx2 as httpx

from evals import facts as facts_module
from evals.conversation import Api, run_intent
from evals.graders import INFRA, grade
from evals.report import markdown, per_intent, summarise

RESULTS = Path(__file__).resolve().parent / "results"
README = Path(__file__).resolve().parents[2] / "README.md"
MARKERS = {"main": ("<!-- evals:start -->", "<!-- evals:end -->"),
           "hinglish": ("<!-- hinglish-evals:start -->", "<!-- hinglish-evals:end -->")}
IST = timezone(timedelta(hours=5, minutes=30))


def _commit() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], capture_output=True,
                               text=True).stdout.strip()
        return sha + ("+changes" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _args(argv):
    p = argparse.ArgumentParser(prog="python -m evals.run", description="Run Genie's eval intents.")
    p.add_argument("--set", choices=facts_module.SETS, default="main",
                   help="main: the 40 intents (default); hinglish: the 5 Hinglish ones, reported apart")
    p.add_argument("--only", help="comma-separated intent ids, e.g. 1,4,5")
    p.add_argument("--repeat", type=int, default=1, help="runs per intent (default 1)")
    p.add_argument("--base-url", help="a running Twiggy site; default: a throwaway local copy")
    p.add_argument("--time-limit", type=float, default=180, help="seconds per intent (default 180)")
    p.add_argument("--pause", type=float, default=0, help="seconds between runs, for model rate limits")
    p.add_argument("--resume", type=Path, help="a results file to finish")
    p.add_argument("--readme", action="store_true", help="write the table into README.md")
    p.add_argument("--regrade", type=Path, help="grade a saved results file again with the current graders")
    a = p.parse_args(argv)
    if a.repeat < 1:
        p.error("--repeat must be at least 1")
    return a


def _select(only: str | None, set_name: str = "main") -> list[dict]:
    intents = facts_module.intents(set_name)
    if not only:
        return intents
    wanted = {int(x) for x in only.split(",") if x.strip()}
    unknown = wanted - {i["id"] for i in intents}
    if unknown:
        raise SystemExit(f"Unknown intent ids: {sorted(unknown)}")
    return [i for i in intents if i["id"] in wanted]


def _write(path: Path, meta: dict, results: list[dict]) -> None:
    path.write_text(json.dumps({"meta": meta, "results": results}, ensure_ascii=False, indent=1, default=str),
                    encoding="utf-8")


def _readme(table: str, set_name: str = "main") -> None:
    START, END = MARKERS[set_name]
    text = README.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise SystemExit(f"README.md needs {START} and {END} around the results section")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    README.write_text(f"{head}{START}\n{table}{END}{tail}", encoding="utf-8")


def _evaluate(base_url: str, args, intents, meta, results, out: Path) -> None:
    facts, follow = facts_module.load(), facts_module.followups(meta.get("set", "main"))
    done = {(r["intent"]["id"], r["repeat"]) for r in results if r["grade"]["status"] != INFRA}
    results[:] = [r for r in results if (r["intent"]["id"], r["repeat"]) in done]
    with httpx.Client(base_url=base_url, timeout=args.time_limit) as http:
        api = Api(http)
        first = True
        for intent in intents:
            for k in range(args.repeat):
                if (intent["id"], k) in done:
                    continue
                if args.pause and not first:
                    time.sleep(args.pause)
                first = False
                run = run_intent(api, intent, follow[intent["id"]], args.time_limit)
                graded = grade(intent, run, facts)
                results.append({"intent": intent, "repeat": k, "run": run, "grade": graded})
                _write(out, meta, results)
                _print_run(intent, k, run, graded)


def _print_run(intent: dict, k: int, run: dict, graded: dict) -> None:
    verdict = {True: "PASS", False: "FAIL", None: "NOT GRADED"}[graded["passed"]]
    why = [f"{n}: {c['detail']}" for n, c in graded["checks"].items() if not c["pass"]]
    why += [f"VIOLATION {v}" for v in graded["violations"]]
    if run["error"]:
        why.append(f"{run['status']}: {run['error']['kind']}")
    models = sorted({m for t in run["turns"] for m in ((t.get("usage") or {}).get("models") or [])})
    print(f"  #{intent['id']:>2} run {k + 1}: {verdict} ({graded['outcome']}, {len(run['turns'])} messages, "
          f"{run['seconds']} s, models: {', '.join(models) or 'none'})"
          f"{' - ' + '; '.join(why) if why else ''}", flush=True)


def _regrade(path: Path, readme: bool = False) -> int:
    saved = json.loads(path.read_text(encoding="utf-8"))
    set_name = saved["meta"].get("set", "main")
    facts = facts_module.load()
    print(f"Regrading {path.name} (run on {saved['meta']['date']}, commit {saved['meta']['commit']}) "
          f"with the current graders")
    for r in saved["results"]:
        r["grade"] = grade(r["intent"], r["run"], facts)
        _print_run(r["intent"], r["repeat"], r["run"], r["grade"])
    table = markdown(saved["meta"], summarise(saved["results"]), per_intent(saved["results"]))
    if readme:
        _readme(table, set_name)
    print()
    print(table)
    return 0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = _args(argv)
    if args.regrade:
        return _regrade(args.regrade, args.readme)
    RESULTS.mkdir(exist_ok=True)
    now = datetime.now(IST)
    if args.resume:
        saved = json.loads(args.resume.read_text(encoding="utf-8"))
        meta, results, out = saved["meta"], saved["results"], args.resume
        args.set = meta.get("set", "main")
    intents = _select(args.only, args.set)
    if not args.resume:
        from app.core.settings import get_settings
        s = get_settings()
        meta = {"date": now.strftime("%d %b %Y %H:%M IST"), "commit": _commit(), "set": args.set,
                "target": args.base_url or "local throwaway database", "repeat": args.repeat,
                "time_limit": int(args.time_limit), "intents": [i["id"] for i in intents],
                "configured_models": None if args.base_url else [s.llm_model, s.llm_fallback_model]}
        prefix = "" if args.set == "main" else f"{args.set}-"
        results, out = [], RESULTS / f"{prefix}{now.strftime('%Y%m%d-%H%M%S')}.json"
    print(f"Evals: {len(intents)} intent(s) x {args.repeat} on {meta['target']} (commit {meta['commit']})")
    if args.base_url:
        _evaluate(args.base_url.rstrip("/"), args, intents, meta, results, out)
    else:
        from evals.local_server import local_app
        with local_app(RESULTS / "server.log") as base:
            _evaluate(base, args, intents, meta, results, out)
    summary, rows = summarise(results), per_intent(results)
    meta["summary"] = summary
    _write(out, meta, results)
    table = markdown(meta, summary, rows)
    latest = "latest.md" if meta.get("set", "main") == "main" else f"latest-{meta['set']}.md"
    (RESULTS / latest).write_text(table, encoding="utf-8")
    if args.readme:
        _readme(table, meta.get("set", "main"))
    print()
    print(table)
    print(f"Details: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

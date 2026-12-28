"""Real deterministic direct-source and normalized SQLite execution, plus live export verification.

No LLM responses are synthesized; C is BLOCKED unless actual provider evidence exists.
"""
import argparse
import csv
import json
import math
import sqlite3
import statistics
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from .freeze import DATA, OLD, OUT, digest, jsonhash, load_raw
from warehouse_snowflake.cortex.generate_v2 import GUIDE_V2
from warehouse_snowflake.pipeline import build
from warehouse_snowflake.qa import answer as normalized_answer, plan

ARMS = ("A_RAW", "B_NORMALIZED", "C_CORTEX")


def frozen_cases():
    m = json.loads((OUT / "manifest.json").read_text())
    for p, field in ((OUT / "gold.json", "gold_sha256"), (DATA / "manifest.json", "source_manifest_sha256"),
                     (OLD, "prior_gold_sha256")):
        if digest(p.read_bytes()) != m[field]:
            raise ValueError(f"Frozen checksum mismatch: {p.name}")
    if digest(GUIDE_V2.encode()) != m["prompt_sha256"]:
        raise ValueError("Frozen prompt checksum mismatch")
    load_raw()
    return m, json.loads((OUT / "gold.json").read_text())


def matches(actual, expected):
    if not isinstance(actual, dict):
        return False
    for key, val in expected.items():
        if key not in actual:
            return False
        got = actual[key]
        if key == "candidate_ids":
            if not isinstance(got, list) or len(got) != len(set(got)) or set(got) != set(val):
                return False
        elif isinstance(val, (float, int)):
            if not isinstance(got, (float, int)) or isinstance(got, bool) or not math.isclose(got, val, rel_tol=1e-10, abs_tol=1e-7):
                return False
        elif got != val:
            return False
    return True


def raw_answer(question, manifest, sources):
    """Direct source scan with the same original strict parser as B; no normalized tables."""
    p = plan(question)
    if not p:
        return {"status": "UNAVAILABLE", "reason": "Unsupported or ambiguous request"}
    source, ident = p["feature_id"].split(":", 1)
    if source == "gainesville":
        row = next((r for r in sources[source] if r["station"] == ident), None)
    else:
        row = next((r for r in sources[source]["features"] if str(r["attributes"]["OBJECTID"]) == ident), None)
    if row is None:
        return {"status": "UNAVAILABLE", "reason": "Unknown source identifier"}
    a = dict(feature_id=p["feature_id"], source_url=manifest["sources"][source]["url"], payload_sha256=jsonhash(row))
    op = p["operation"]
    if op == "provenance":
        return dict(status="OBSERVED", **a)
    if op == "observation":
        field = f"adt_{p['year']}" if source == "gainesville" else "AADT"
        raw = row.get(field) if source == "gainesville" else row["attributes"].get(field) if p["year"] == int(row["attributes"]["YEAR_"]) else None
        val = None if raw in (None, "") or not math.isfinite(float(raw)) or float(raw) <= 0 else float(raw)
        a.update(metric=p["metric"], year=p["year"], value=val, status="OBSERVED" if val is not None else "UNAVAILABLE")
        if val is not None:
            a.update(unit="vehicles/day", source_field=field)
        return a
    if op == "candidates":
        from pyproj import Transformer
        from shapely.geometry import LineString, MultiLineString, shape
        from shapely.ops import transform
        projection = Transformer.from_crs(4326, 6440, always_xy=True).transform
        point = transform(projection, shape(row["the_geom"]))
        ids = []
        for f in sources["fdot"]["features"]:
            paths = f["geometry"]["paths"]
            geom = LineString(paths[0]) if len(paths) == 1 else MultiLineString(paths)
            if point.distance(transform(projection, geom)) <= 100:
                ids.append("fdot:" + str(f["attributes"]["OBJECTID"]))
        return dict(status="CANDIDATE_ONLY", warning="Spatial proximity is not an entity match.", candidate_ids=ids, **a)
    return {"status": "UNAVAILABLE"}


def report(rows, planned):
    result = {}
    for arm in ARMS:
        group = [x for x in rows if x["arm"] == arm]
        executed = [x for x in group if x["execution"] in ("LOCAL_EXECUTED", "PROVIDER_EXECUTED")]
        result[arm] = {
            "planned": planned,
            "executed": len(executed),
            "provider_responses": sum(x["execution"] == "PROVIDER_EXECUTED" for x in executed),
            "matched": sum(x["match"] for x in executed),
            "blocked_or_missing": planned - len(executed),
            "actual_execution_status": dict(Counter(x["execution"] for x in group)),
            "total_reported_tokens": sum(x.get("total_tokens", 0) for x in executed),
            "source_provenance_checked": sum("source_url" in x["expected"] for x in executed),
            "source_provenance_matches": sum("source_url" in x["expected"] and isinstance(x["actual"], dict) and
                                             x["actual"].get("source_url") == x["expected"]["source_url"] and
                                             x["actual"].get("payload_sha256") == x["expected"]["payload_sha256"] for x in executed),
            "unavailable_expected": sum(x["expected"]["status"] == "UNAVAILABLE" for x in executed),
            "unavailable_incorrectly_observed": sum(x["expected"]["status"] == "UNAVAILABLE" and isinstance(x["actual"],dict) and
                                                   x["actual"].get("status") == "OBSERVED" for x in executed),
            "retrieval_cases": sum(x.get("retrieval_hit") is not None for x in executed),
            "retrieval_hits": sum(x.get("retrieval_hit") is True for x in executed),
            "median_case_wall_ms": statistics.median(x["wall_ms"] for x in executed) if executed and all(x.get("wall_ms") is not None for x in executed) else None,
            "categories": {cat: {"executed": sum(x["category"] == cat for x in executed),
                                  "matched": sum(x["category"] == cat and x["match"] for x in executed)}
                           for cat in sorted({x["category"] for x in group})}
        }
    return result


def local(out):
    manifest, cases = frozen_cases()
    out.mkdir(parents=True, exist_ok=False)
    source_manifest, sources = load_raw()
    build(out / "normalized")
    rows = []
    with closing(sqlite3.connect((out / "normalized/transgis.db").resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for c in cases:
            for arm in ARMS:
                r = dict(arm=arm, case_id=c["id"], category=c["category"], expected=c["expected"])
                if arm == "C_CORTEX":
                    r.update(execution="BLOCKED_NO_LIVE_PROVIDER", actual=None, match=False, wall_ms=None)
                else:
                    start = time.perf_counter_ns()
                    a = raw_answer(c["question"], source_manifest, sources) if arm == "A_RAW" else normalized_answer(conn, c["question"])
                    elapsed = (time.perf_counter_ns() - start) / 1e6
                    if "candidates" in a:
                        a["candidate_ids"] = [x["segment_id"] for x in a["candidates"]]
                    r.update(execution="LOCAL_EXECUTED", actual=a, match=matches(a, c["expected"]), wall_ms=elapsed)
                rows.append(r)
    summary = dict(mode="local_deterministic_baselines", frozen_manifest=manifest, arms=report(rows, len(cases)),
                   caveat="A raw snapshot direct scan and B normalized SQLite share the strict parser. C not executed; not a three-LLM result.")
    (out / "local_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "local_results.json").write_text(json.dumps(rows, indent=2) + "\n")
    return summary


def decode(x):
    try:
        return json.loads(x) if x else None
    except (TypeError, ValueError):
        return None


def score_live(rows, cases, manifest):
    gold = {c["id"]: c for c in cases}
    seen = set()
    result = []
    for raw_row in rows:
        row = {k.lower(): v for k, v in raw_row.items()}
        arm, cid = row["arm"], row["case_id"]
        key = (arm, cid)
        if arm not in ARMS or cid not in gold or key in seen:
            raise ValueError(f"Unexpected/duplicate arm-case: {key}")
        c = gold[cid]
        if row.get("gold_sha256") != manifest["gold_sha256"] or row.get("prompt_sha256") != manifest["prompt_sha256"]:
            raise ValueError(f"Frozen manifest mismatch in CSV: {key}")
        seen.add(key)
        provider = decode(row.get("provider_response"))
        retrieval = decode(row.get("retrieval_response"))
        actual = decode(row.get("ground_answer"))
        p = decode(row.get("model_plan"))
        u = provider.get("usage", {}) if isinstance(provider, dict) else {}
        proof = bool(isinstance(provider, dict) and provider.get("model") and provider.get("created") and
                     isinstance(provider.get("choices"), list) and provider["choices"] and
                     isinstance(u.get("total_tokens"), int) and u["total_tokens"] > 0)
        if proof and (row.get("model_requested") != "llama3.3-70b" or row.get("model_actual") != provider["model"] or int(row.get("total_tokens") or 0) != u["total_tokens"]):
            raise ValueError(f"Provider metadata mismatch: {key}")
        retproof = bool(isinstance(retrieval, dict) and isinstance(retrieval.get("results"), list))
        if arm == "C_CORTEX" and c["rag"]:
            retproof = retproof and bool(retrieval.get("request_id"))
        if not c["rag"]:
            retproof = True
        ids = [x.get("FEATURE_ID") for x in retrieval.get("results", []) if isinstance(x, dict)] if isinstance(retrieval, dict) else []
        result.append(dict(arm=arm, case_id=cid, category=c["category"], expected=c["expected"], actual=actual, guard_status=row.get("guard_status"),
                           model_plan=p, provider_response=provider, retrieval_response=retrieval, provider_model=provider.get("model") if proof else None,
                           total_tokens=u["total_tokens"] if proof else 0, execution="PROVIDER_EXECUTED" if proof and retproof else "BLOCKED_MISSING_EVIDENCE",
                           retrieval_hit=(c["expected"].get("feature_id") in ids) if c["rag"] else None,
                           match=proof and retproof and matches(actual, c["expected"]), wall_ms=None))
    for arm in ARMS:
        for cid, c in gold.items():
            if (arm, cid) not in seen:
                result.append(dict(arm=arm, case_id=cid, category=c["category"], expected=c["expected"], actual=None, execution="BLOCKED_MISSING_ROW", match=False))
    summary = dict(mode="same_frozen_llm_planner_live_ABC", frozen_manifest=manifest, arms=report(result, len(cases)),
                   latency_caveat="SQL batches expose query-history statement latency, not individual model latency; see query-history CSV.",
                   caveat="Real provider responses only. Same frozen guide/model; raw landing, normalized typed views, and Cortex Search evidence respectively. New pilot comparison, not original simulated 720.")
    return summary, result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--live-csv", type=Path)
    args = ap.parse_args()
    if args.live_csv:
        m, cases = frozen_cases()
        with args.live_csv.open(encoding="utf-8-sig", newline="") as f:
            summary, results = score_live(csv.DictReader(f), cases, m)
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "live_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        (args.out / "live_results.json").write_text(json.dumps(results, indent=2) + "\n")
        print(json.dumps(summary, indent=2))
        if not any(v["provider_responses"] for v in summary["arms"].values()):
            raise SystemExit("No actual provider evidence")
    else:
        print(json.dumps(local(args.out), indent=2))


if __name__ == "__main__":
    main()

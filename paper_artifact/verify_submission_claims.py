#!/usr/bin/env python3
"""Verify submitted-paper table exports against the 455-row ledger and recorded CSVs.

This is an artifact-consistency check. It does not rerun source reconciliation,
maxT permutations, production temporal queries, or the original 661-date benchmark.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
LEDGER = BASE / "CLAIMS_LEDGER.csv"
EXPORTS = BASE / "evidence_exports"


def read_csv(path: Path):
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def ledger_rows():
    rows = read_csv(LEDGER)
    assert len(rows) == 455, f"Expected 455 ledger records, got {len(rows)}"
    assert [int(r["index"]) for r in rows] == list(range(455)), "Ledger indices are not 0..454"
    return {int(r["index"]): r for r in rows}


def ledger_value(ledger, idx):
    return ledger[idx]["value"]


def quantile_linear(values, q):
    values = sorted(float(x) for x in values)
    if not values:
        raise AssertionError("Empty sample")
    x = (len(values) - 1) * q
    lo = math.floor(x)
    hi = math.ceil(x)
    if lo == hi:
        return values[lo]
    return values[lo] * (hi - x) + values[hi] * (x - lo)


def close(a, b, tol=1e-8):
    return abs(float(a) - float(b)) <= tol


def check_table_i(ledger):
    rows = read_csv(EXPORTS / "table_I_source_reconciliation.csv")
    by_check = {r["Check"]: r for r in rows}
    expected = {
        "Source rows": ("540729", "553176"),
        "Distinct symbols": ("479", "479"),
        "Observed dates": ("6642", "6642"),
        "Duplicate symbol-date groups": ("0", "1640"),
        "Conflicting duplicate groups": ("—", "0"),
        "Unique consistent daywise keys": ("—", "551536"),
        "Nonpositive closes": ("159", "—"),
        "Unmatched adjusted-source keys": ("209", "—"),
        "Matched keys across sources": ("—", "540520"),
        "Close difference > NPR 0.01": ("—", "308005 (56.98%)"),
        "Close difference <= NPR 0.01": ("—", "232515 (43.02%)"),
    }
    for key, (adj, day) in expected.items():
        assert key in by_check, f"Missing Table I row: {key}"
        assert by_check[key]["Adjusted"] == adj and by_check[key]["Daywise"] == day, key
    assert ledger_value(ledger, 0) == "540729"
    assert ledger_value(ledger, 10) == "553176"
    assert ledger_value(ledger, 17) == "308005"
    assert ledger_value(ledger, 18) == "232515"
    return len(rows)


def check_table_ii(ledger):
    rows = read_csv(EXPORTS / "table_II_real_data_maxT.csv")
    assert len(rows) == 3
    expected = [
        ("Adjusted raw", 423, 422, 29, 28),
        ("Adjusted, market-residualized", 425, 424, 34, 33),
        ("Daywise raw", 427, 426, 52, 51),
    ]
    for row, (name, max_idx, q95_idx, p_idx, disc_idx) in zip(rows, expected):
        assert row["Specification"] == name
        assert close(row["Max |r|"], ledger_value(ledger, max_idx), 1e-12)
        assert close(row["Null q.95"], ledger_value(ledger, q95_idx), 1e-12)
        assert close(row["Minimum adjusted p"], ledger_value(ledger, p_idx), 1e-12)
        assert row["Discoveries"] == ledger_value(ledger, disc_idx) == "0"
        assert row["Family size"] == "1900"
    # Explicitly protect the later corrected values used in the submitted PDF.
    assert ledger_value(ledger, 374) != ledger_value(ledger, 422)
    assert ledger_value(ledger, 376) != ledger_value(ledger, 424)
    assert close(rows[0]["Null q.95"], 0.692385556289376, 1e-12)
    assert close(rows[1]["Null q.95"], 0.610775707997657, 1e-12)
    assert close(rows[2]["Null q.95"], 0.673135379625253, 1e-12)
    return len(rows)


def check_table_iii():
    raw = read_csv(BASE / "replay_30pos_20rep.trials.csv")
    assert len(raw) == 600, f"Expected 600 replay trials, got {len(raw)}"
    by_position = {}
    for r in raw:
        by_position.setdefault(int(r["correction_index"]), []).append(r)
    assert len(by_position) == 30
    assert all(len(v) == 20 for v in by_position.values())
    table = read_csv(EXPORTS / "table_III_correction_replay.csv")
    specs = [
        ("Full recomputation", "full_recompute_s", "full_replayed_sessions"),
        ("Checkpoint-suffix replay", "checkpoint_suffix_s", "checkpoint_replayed_sessions"),
        ("Bounded-window replay", "bounded_window_s", "bounded_replayed_sessions"),
    ]
    assert len(table) == 3
    for row, (name, time_col, session_col) in zip(table, specs):
        vals = [float(r[time_col]) for r in raw]
        sessions = [float(r[session_col]) for r in raw]
        median_ms = statistics.median(vals) * 1000
        p95_ms = quantile_linear(vals, 0.95) * 1000
        median_sessions = statistics.median(sessions)
        assert row["Method"] == name
        assert close(row["Median latency (ms)"], median_ms, 1e-7)
        assert close(row["p95 latency (ms)"], p95_ms, 1e-7)
        assert close(row["Median replayed sessions"], median_sessions, 1e-7)
        assert int(row["Timed trials"]) == 600
    return len(raw)


def check_table_iv(ledger):
    rows = read_csv(EXPORTS / "table_IV_temporal_queries.csv")
    specs = [
        ("VALID AT only", 285, 286, 287, 288),
        ("KNOWN AT only", 290, 291, 292, 293),
        ("Combined bitemporal", 295, 296, 297, 298),
        ("Adjusted vintage", 300, 301, 302, 303),
        ("Daywise vintage", 305, 306, 307, 308),
    ]
    assert len(rows) == 5
    for row, (name, n, med, p95, reps) in zip(rows, specs):
        assert row["Query workload"] == name
        assert row["Rows returned"] == ledger_value(ledger, n)
        assert close(row["Median latency (ms)"], ledger_value(ledger, med), 1e-8)
        assert close(row["p95 latency (ms)"], ledger_value(ledger, p95), 1e-8)
        assert row["Timed executions"] == ledger_value(ledger, reps) == "120"
    return len(rows)


def check_table_v(ledger):
    raw = read_csv(BASE / "scaling_15_configurations.csv")
    table = read_csv(EXPORTS / "table_V_scaling.csv")
    assert len(raw) == len(table) == 15
    pairs = set()
    for src, out in zip(sorted(raw, key=lambda r: (int(r["N"]), int(r["W"]))),
                        sorted(table, key=lambda r: (int(r["N"]), int(r["W"])))):
        n, w, lag = int(src["N"]), int(src["W"]), int(src["L"])
        assert lag == 5
        assert (n, w) not in pairs
        pairs.add((n, w))
        assert int(out["Pair-lags"]) == int(src["duckdb_sql_output_rows"]) == n * (n - 1) * lag
        assert close(out["Numba p50 (ms)"], src["numba_update_p50_ms"], 0.00051)
        assert close(out["Numba p95 (ms)"], src["numba_update_p95_ms"], 0.00051)
        assert close(out["NumPy p50 (ms)"], float(src["numpy_snapshot_p50_s"]) * 1000, 0.0051)
        assert close(out["DuckDB SQL p50 (ms)"], float(src["duckdb_sql_snapshot_p50_s"]) * 1000, 0.051)
        assert close(out["Numba peak RSS (MiB)"], src["numba_peak_rss_mb"], 0.051)
        assert src["numba_correct"].lower() == "true"
        assert src["duckdb_sql_correct"].lower() == "true"
    case = next(r for r in raw if int(r["N"]) == 479 and int(r["W"]) == 120)
    assert int(case["index_series"]) == 17 and int(case["non_index_series"]) == 462
    assert close(case["numba_update_p50_ms"], ledger_value(ledger, 235), 1e-9)
    assert close(case["numba_update_p95_ms"], ledger_value(ledger, 236), 1e-9)
    assert close(case["numpy_snapshot_p50_s"], ledger_value(ledger, 238), 1e-9)
    assert close(case["duckdb_sql_snapshot_p50_s"], ledger_value(ledger, 242), 1e-9)
    return len(table)


def check_summary_exports(ledger):
    # Separate synthetic suites; never pool their counts.
    syn = read_csv(EXPORTS / "synthetic_validation_suites.csv")
    assert len(syn) == 7
    assert ledger_value(ledger, 40) == "93/100 = 0.9300"
    assert ledger_value(ledger, 42) == "4/100 = 0.0400"
    assert ledger_value(ledger, 383) == "17/20 = 0.8500"
    assert ledger_value(ledger, 384) == "0/30 = 0.0000"
    # The real-data maxT family design and correction correctness aggregates are ledger-only.
    max_design = read_csv(EXPORTS / "real_data_maxT_design.csv")
    assert len(max_design) == 3
    assert all(r["Family size"] == "1900" and r["Permutations per replicate"] == "19999"
               and r["Minimum adjusted-p resolution"] == "5e-05"
               and r["FWER alpha"] == "0.05" and r["Discoveries"] == "0" for r in max_design)
    correctness = read_csv(EXPORTS / "correction_correctness_summary.csv")
    c = {r["Metric"]: r["Value"] for r in correctness}
    assert c["Intermediate six-sum comparisons"] == ledger_value(ledger, 433)
    assert c["Sampled exhaustive-reference comparisons"] == ledger_value(ledger, 386)
    assert close(c["Maximum absolute correlation error"], ledger_value(ledger, 65), 1e-28)
    # Production temporal table vs separate controlled fixture.
    temporal = read_csv(EXPORTS / "temporal_query_fixture_summary.csv")
    t = {r["Metric"]: r["Value"] for r in temporal}
    assert t["Production candidate versions"] == "32300"
    assert t["Adjusted-source candidate versions"] == "30400"
    assert t["Daywise-source candidate versions"] == "1900"
    assert t["Controlled fixture rows"] == "6786800"
    assert t["Controlled fixture rows returned"] == "1900"
    assert close(t["Controlled fixture median latency"], ledger_value(ledger, 399), 1e-8)
    assert close(t["Controlled fixture p95 latency"], ledger_value(ledger, 400), 1e-8)
    return {"synthetic_suite_rows": len(syn), "maxT_design_rows": len(max_design), "correction_correctness_metrics": len(correctness), "temporal_fixture_metrics": len(temporal)}


def check_operational_summary():
    p = ROOT / "verification" / "operational_replay_snapshot_summary.json"
    summary = json.loads(p.read_text(encoding="utf-8"))
    assert summary["snapshots"] == 17
    assert summary["nonempty_snapshots"] == 15
    assert summary["empty_snapshots"] == 2
    assert summary["candidate_records_total"] == 11298
    assert summary["configuration"]["window_sessions"] == 60
    assert summary["configuration"]["maximum_lag"] == 3
    return summary["snapshots"], summary["candidate_records_total"]


def main():
    ledger = ledger_rows()
    results = {
        "ledger_records": 455,
        "table_I_rows": check_table_i(ledger),
        "table_II_rows": check_table_ii(ledger),
        "table_III_recorded_trials": check_table_iii(),
        "table_IV_rows": check_table_iv(ledger),
        "table_V_configurations": check_table_v(ledger),
    }
    results["summary_exports"] = check_summary_exports(ledger)
    snaps, candidates = check_operational_summary()
    results["operational_capture"] = {"snapshots": snaps, "candidate_records": candidates}
    pdf = BASE / "submitted" / "FinRel_ICDE2027_Industry_Final.pdf"
    assert pdf.is_file(), "Submitted PDF missing"
    pdf_hash = hashlib.sha256(pdf.read_bytes()).hexdigest()
    recorded_hash = (BASE / "submitted" / "SUBMITTED_PDF_SHA256.txt").read_text().strip()
    assert pdf_hash == recorded_hash, "Submitted PDF hash does not match recorded checksum"
    results["submitted_pdf_sha256"] = pdf_hash
    results["note"] = "Consistency verification only; no raw-market experiment rerun."
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

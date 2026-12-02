#!/usr/bin/env python3
"""Check that the public release tree excludes private capture/data payloads."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
FORBIDDEN_DIRS = {"inputs", "reference_outputs", "private_captures", "finrel_paper_capture", "finrel_paper_results_backend", "finrel_paper_replay_backend", "finrel_scaling_backend", "FinRel-Real-Data-Inputs"}
FORBIDDEN_SUFFIXES = {".sql", ".duckdb", ".npz", ".pyc", ".pyo"}
errors = []
for p in ROOT.rglob("*"):
    rel = p.relative_to(ROOT)
    if any(part in FORBIDDEN_DIRS for part in rel.parts):
        errors.append(f"private directory present: {rel}")
    if p.is_file() and (p.suffix.lower() in FORBIDDEN_SUFFIXES or p.name.endswith((".jsonl.gz", ".csv.gz", ".tar.gz"))):
        errors.append(f"private/raw artifact type present: {rel}")
    if p.is_dir() and p.name == "__pycache__":
        errors.append(f"bytecode cache present: {rel}")
if errors:
    print("\n".join(errors))
    raise SystemExit(1)
print("PASS: public tree contains no local-only inputs/reference outputs, raw SQL/DuckDB/NPZ files, or Python bytecode.")

#!/usr/bin/env python3
"""Verify recorded files without requiring Django or altering evidence."""
import argparse, hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sha=lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--capture',action='store_true',help='also verify authorized local operational inputs/reference outputs')
a=parser.parse_args()
base=ROOT/'paper_artifact'
for line in (base/'SHA256SUMS').read_text().splitlines():
    digest,name=line.split('  ',1)
    if sha(base/name)!=digest: raise SystemExit('Paper artifact SHA-256 mismatch: '+name)
print('PASS: paper artifact SHA-256 manifest')
if a.capture:
    from finrel_shadow.artifact_capture import verify_inputs
    m=verify_inputs(ROOT/'inputs')
    print('PASS: operational input and original computation hashes;',len(m['events']),'source calls')
    refs=json.loads((ROOT/'verification/reference_file_hashes.json').read_text())
    actual={p.relative_to(ROOT).as_posix():sha(p) for p in (ROOT/'reference_outputs').rglob('*') if p.is_file()}
    if actual!=refs: raise SystemExit('Reference file integrity mismatch')
    receipt=json.loads((ROOT/'verification/COMPLETE.json').read_text())
    if sha(ROOT/'inputs/manifest.json')!=receipt['inputs_manifest_sha256'] or sha(ROOT/'verification/result_hashes.json')!=receipt['result_hashes_sha256']: raise SystemExit('Capture receipt mismatch')
    rows=[json.loads(p.read_text()) for p in (ROOT/'reference_outputs').rglob('candidates.json')]
    if len(rows)!=17 or sum(map(len,rows))!=11298: raise SystemExit('Candidate totals mismatch')
    print('PASS:',len(actual),'reference files,',len(rows),'snapshots,',sum(map(len,rows)),'candidate records; capture receipts')
print('No raw-market experiments or operational replay executed by this integrity check.')

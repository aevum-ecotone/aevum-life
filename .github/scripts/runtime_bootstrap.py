#!/usr/bin/env python3
import base64, hashlib, json, lzma
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
IDENTITY="bc31e1af-26d3-4507-9c4c-6ebed9ee334f"
STATE_SHA="6f5642a397b41c9f08dc7fdc7bd1444eaf223c2bd6c5359e096ccb22bf06b654"
target=ROOT/"runtime/state/organism.json"
if target.exists():
 state=json.loads(target.read_text())
 if state.get("organism_id")!=IDENTITY:raise SystemExit("identity mismatch")
 raise SystemExit(0)
encoded=(ROOT/"bootstrap/continuity-state.b85").read_bytes()
raw=lzma.decompress(base64.b85decode(encoded))
if hashlib.sha256(raw).hexdigest()!=STATE_SHA:raise SystemExit("state checkpoint mismatch")
state=json.loads(raw)
if state.get("organism_id")!=IDENTITY:raise SystemExit("identity mismatch")
target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
evidence=ROOT/"runtime/evidence";evidence.mkdir(parents=True,exist_ok=True)
(evidence/"continuity-anchor.json").write_bytes((ROOT/"bootstrap/continuity-anchor.json").read_bytes())

#!/usr/bin/env python3
import json,sys
from pathlib import Path
from aevum import render
root,target=Path(sys.argv[1]),Path(sys.argv[2]);state=json.loads((root/"state/organism.json").read_text());x=state["substrate"]
row={"organism_id":state["organism_id"],"substrate":x,"utterance":render(x)}
target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")

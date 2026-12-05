#!/usr/bin/env python3
import json,sys
from pathlib import Path
from aevum import render,status
root,target=Path(sys.argv[1]),Path(sys.argv[2]);state=json.loads((root/"state/organism.json").read_text());view=status(state)
row={"organism_id":state["organism_id"],"substrate":state["substrate"],"expression":render(state["substrate"]),"vitals":{"cycle":view["cycle"],"next_transition":view["next_transition"],"units":view["units"],"resource":view["resource"],"field":view["field"]}}
target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")

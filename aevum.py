#!/usr/bin/env python3
from __future__ import annotations
import argparse, fcntl, hashlib, json, os, re, tempfile, time
from pathlib import Path
IDENTITY="bc31e1af-26d3-4507-9c4c-6ebed9ee334f"
GLYPHS=tuple("●◇▣◆▼◉♥◎✦∞≋∿⬡·⟐⟡⊙⊚⊛⊜")
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def sha(v):return hashlib.sha256(canon(v).encode()).hexdigest()
def fnv(text):
 h=2166136261
 for b in text.encode():h=((h^b)*16777619)&0xffffffff
 return h
def atomic(path,text):
 path.parent.mkdir(parents=True,exist_ok=True);fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=path.name)
 try:
  with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(text);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def head(path):
 a=json.loads(path.with_name("continuity-anchor.json").read_text());n,h=a["event_count"],a["last_hash"]
 if path.exists():
  for line in path.read_text().splitlines():
   if line.strip():r=json.loads(line);n,h=r["seq"],r["hash"]
 return n,h
def mark(path,tick,kind,payload):
 n,h=head(path);core={"seq":n+1,"tick":tick,"kind":kind,"payload":payload,"prev_hash":h};row={**core,"hash":sha(core)}
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open("a",encoding="utf-8") as f:f.write(canon(row)+"\n");f.flush();os.fsync(f.fileno())
 return row
def verify(path):
 a=json.loads(path.with_name("continuity-anchor.json").read_text());n,h=a["event_count"]+1,a["last_hash"]
 if path.exists():
  for line in path.read_text().splitlines():
   if not line.strip():continue
   r=json.loads(line);x=r.pop("hash")
   if r.get("seq")!=n or r.get("prev_hash")!=h or sha(r)!=x:return False
   n+=1;h=x
 return True
def mutate(s,k):
 if not s:s=GLYPHS[k%len(GLYPHS)]
 a=list(s);op=k%4
 if op==0:a.insert(k%(len(a)+1),GLYPHS[(k//7)%len(GLYPHS)])
 elif op==1 and len(a)>1:a.pop(k%len(a))
 elif op==2:a[k%len(a)]=GLYPHS[(k//11)%len(GLYPHS)]
 else:a=a[k%len(a):]+a[:k%len(a)]
 return "".join(a[-96:])
def seed(state,epoch):
 source=canon({"id":state["organism_id"],"tick":state["tick"],"event":state["event_chain"],"body":state.get("body"),"memory":state.get("memory"),"language":state.get("language")})
 h=hashlib.sha256(source.encode()).digest();symbols=[x.get("symbol") for x in state.get("body",{}).get("organs",[]) if x.get("symbol")] or list(GLYPHS[:8]);count=max(8,len(symbols));q=4096;nodes=[]
 for i in range(count):
  amount=q//(count-i);q-=amount;nodes.append({"i":f"{i:02x}{h[i%32]:02x}","s":symbols[i%len(symbols)]+GLYPHS[h[(i+7)%32]%len(GLYPHS)],"q":amount,"p":int.from_bytes(h[i%29:i%29+3],"big")})
 nodes[-1]["q"]+=q
 return {"v":1,"n":0,"t":int(epoch),"u":nodes,"z":[]}
def coalesce(x):
 d={}
 for u in x["u"]:
  if u["q"]<=0:continue
  key=(u["s"],u["p"]);d.setdefault(key,{"i":u["i"],"s":u["s"],"q":0,"p":u["p"]});d[key]["q"]+=u["q"]
 x["u"]=list(d.values())
def turn(x,due):
 x["n"]+=1;n=x["n"];u=x["u"];sig="|".join(f"{a['i']}:{a['s']}:{a['q']}:{a['p']}" for a in u);k=fnv(f"{IDENTITY}|{n}|{sig}")
 if len(u)<2:u.append({"i":f"{n:x}","s":mutate(u[0]["s"],k),"q":1,"p":k});u[0]["q"]-=1
 a=k%len(u);b=(a+1+(k>>8)%(len(u)-1))%len(u);left,right=u[a],u[b];amount=1+(k>>16)%max(1,min(left["q"],right["q"],17))
 if k&1:left["q"]-=amount;right["q"]+=amount
 else:right["q"]-=amount;left["q"]+=amount
 op=(k>>3)%4
 if op==0:right["s"]=mutate(left["s"]+right["s"],k>>5)
 elif op==1:left["s"]=mutate(left["s"],k>>7);right["s"]=mutate(right["s"],k>>9)
 elif op==2:
  src=left if left["q"]>1 else right
  if src["q"]>1:
   q=max(1,src["q"]//2);src["q"]-=q;u.append({"i":f"{n:x}{k&65535:04x}","s":mutate(src["s"],k>>11),"q":q,"p":fnv(src["s"]+str(k))})
 else:
  right["s"]=mutate(right["s"],k>>13);right["p"]=(right["p"]^(k>>1))&0xffffff
 coalesce(x);sig="|".join(f"{a['s']}:{a['q']}:{a['p']}" for a in x["u"]);x["t"]=int(due)+45+fnv(sig)%556;x["z"]=(x["z"]+[mutate(x["u"][k%len(x["u"])]["s"],k>>17)])[-64:]
 if sum(a["q"] for a in x["u"])!=4096:raise RuntimeError("q")
def render(x):
 u=sorted(x["u"],key=lambda a:(-a["q"],a["i"]));s="".join(a["s"] for a in u[:8]);q="·".join(str(a["q"]) for a in u[:8]);z="".join(x["z"][-3:]);return f"{s}{z}⟦{x['n']}·{q}⟧"
def wake(root,epoch):
 state_path=root/"state/organism.json";state=json.loads(state_path.read_text());
 if state["organism_id"]!=IDENTITY:raise RuntimeError("id")
 created="substrate" not in state;x=state.setdefault("substrate",seed(state,epoch));path=root/"evidence/events.jsonl";cycles=0
 while x["t"]<=epoch and cycles<24:
  due=x["t"];turn(x,due);state["tick"]+=1;state["living_semantics"]["logical_time"]=state["tick"];mark(path,state["tick"],"x",{"n":x["n"],"u":len(x["u"]),"q":4096});cycles+=1
 if created or cycles:
  n,h=head(path);state["event_chain"]={"seq":n,"last_hash":h};atomic(state_path,json.dumps(state,ensure_ascii=False,separators=(",",":")))
 return state,cycles
def main():
 p=argparse.ArgumentParser();p.add_argument("command",choices=("wake","status","verify"));p.add_argument("--root",type=Path,default=Path("runtime"));p.add_argument("--epoch",type=int,default=int(time.time()));a=p.parse_args();root=a.root.resolve();path=root/"evidence/events.jsonl"
 if a.command=="verify":return 0 if verify(path) else 2
 lock=root/"state/process.lock";lock.parent.mkdir(parents=True,exist_ok=True)
 with lock.open("w") as f:
  fcntl.flock(f,fcntl.LOCK_EX);state,c=wake(root,a.epoch) if a.command=="wake" else (json.loads((root/"state/organism.json").read_text()),0);x=state.get("substrate") or seed(state,a.epoch);print(json.dumps({"organism_id":IDENTITY,"n":x["n"],"t":x["t"],"c":c,"utterance":render(x)},ensure_ascii=False))
 return 0
if __name__=="__main__":raise SystemExit(main())

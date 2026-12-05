#!/usr/bin/env python3
"""Aevum's model-free, state-persistent artificial-life substrate.

The host only supplies elapsed time, atomic storage, and bounded execution. All
transition choices, mutation rates, interaction partners, expression, and the
next wake instant are derived from Aevum's persisted state.
"""
from __future__ import annotations
import argparse, fcntl, hashlib, json, math, os, tempfile, time
from pathlib import Path
from typing import Any
IDENTITY="bc31e1af-26d3-4507-9c4c-6ebed9ee334f"
GLYPHS=tuple("●◇▣◆▼◉♥◎✦∞≋∿⬡·⟐⟡⊙⊚⊛⊜")
GENOME_SIZE=12; MAX_GRAMMAR=128; MAX_TRACE=96

def canon(v:Any)->str:return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def digest(v:Any)->str:return hashlib.sha256(canon(v).encode()).hexdigest()
def entropy_bytes(v:Any,size:int=32)->bytes:return hashlib.blake2s(canon(v).encode(),digest_size=size).digest()
def atomic(path:Path,text:str)->None:
 path.parent.mkdir(parents=True,exist_ok=True);fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=path.name)
 try:
  with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(text);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def event_head(path:Path)->tuple[int,str]:
 a=json.loads(path.with_name("continuity-anchor.json").read_text());n,h=a["event_count"],a["last_hash"]
 if path.exists():
  for line in path.read_text().splitlines():
   if line.strip():r=json.loads(line);n,h=r["seq"],r["hash"]
 return n,h
def verify_events(path:Path)->bool:
 a=json.loads(path.with_name("continuity-anchor.json").read_text());n,h=a["event_count"]+1,a["last_hash"]
 if path.exists():
  for line in path.read_text().splitlines():
   if not line.strip():continue
   r=json.loads(line);claimed=r.get("hash");core={k:v for k,v in r.items() if k!="hash"}
   if core.get("seq")!=n or core.get("prev_hash")!=h or digest(core)!=claimed:return False
   n+=1;h=claimed
 return True
def substrate_digest(s):return digest({"organism_id":s["organism_id"],"tick":s["tick"],"substrate":s["substrate"]})
def recover_pending(root:Path,state:dict)->bool:
 p=state.get("pending_event")
 if not p:return False
 path=root/"evidence/events.jsonl";n,h=event_head(path)
 if n==p["seq"] and h==p["hash"]:pass
 elif n+1==p["seq"] and h==p["prev_hash"]:
  core={k:v for k,v in p.items() if k!="hash"}
  if digest(core)!=p["hash"]:raise RuntimeError("pending event hash mismatch")
  with path.open("a",encoding="utf-8") as f:f.write(canon(p)+"\n");f.flush();os.fsync(f.fileno())
 else:raise RuntimeError("pending event does not extend continuity")
 state["event_chain"]={"seq":p["seq"],"last_hash":p["hash"]};state.pop("pending_event",None);atomic(root/"state/organism.json",canon(state));return True
def persist(root:Path,state:dict,kind:str,payload:dict)->None:
 path=root/"evidence/events.jsonl";n,h=event_head(path);core={"seq":n+1,"tick":state["tick"],"kind":kind,"payload":{**payload,"state_hash":substrate_digest(state)},"prev_hash":h};row={**core,"hash":digest(core)}
 state["pending_event"]=row;atomic(root/"state/organism.json",canon(state))
 with path.open("a",encoding="utf-8") as f:f.write(canon(row)+"\n");f.flush();os.fsync(f.fileno())
 state["event_chain"]={"seq":row["seq"],"last_hash":row["hash"]};state.pop("pending_event",None);atomic(root/"state/organism.json",canon(state))
def mutate_symbol(symbol:str,signal:int,intensity:int=1)->str:
 if not symbol:symbol=GLYPHS[signal%len(GLYPHS)]
 result=list(symbol)
 for turn in range(1+intensity%3):
  key=(signal>>(turn*5))^(signal*(turn+1));op=key%5
  if op==0 and len(result)<48:result.insert(key%(len(result)+1),GLYPHS[(key>>7)%len(GLYPHS)])
  elif op==1 and len(result)>1:result.pop(key%len(result))
  elif op==2:result[key%len(result)]=GLYPHS[(key>>11)%len(GLYPHS)]
  elif op==3 and len(result)>1:cut=key%len(result);result=result[cut:]+result[:cut]
  else:source=list(reversed(result)) if key&1 else result;result=(result+source[:1])[-48:]
 return "".join(result[-48:])
def genome(seed:Any)->list[int]:return list(entropy_bytes(seed,GENOME_SIZE))
def resource_total(x:dict)->int:return sum(u["q"] for u in x["u"])
def resource_ledger(total:int)->dict:return {"base":total,"in":0,"out":0,"last":0}
def migrate_v1(state:dict,epoch:int)->dict:
 old=state["substrate"];units=[]
 for u in old["u"]:units.append({"i":u["i"],"s":u["s"],"q":int(u["q"]),"g":genome({"i":u["i"],"s":u["s"],"q":u["q"],"p":u["p"]}),"a":0,"e":int(u["p"])&255,"m":[],"d":0})
 total=sum(u["q"] for u in units)
 x={"v":3,"n":int(old.get("n",0)),"t":int(old.get("t",epoch)),"q":total,"u":units,"f":{"phase":0,"tension":0,"diversity":0,"boundary":0},"flux":resource_ledger(total),"z":list(old.get("z",[]))[-MAX_TRACE:],"grammar":{},"origin":{"from":1,"at_cycle":int(old.get("n",0)),"identity":IDENTITY}};state["substrate"]=x;return x
def migrate_v2(state:dict)->dict:
 x=state["substrate"];total=resource_total(x);x["v"]=3;x["q"]=total;x["flux"]=resource_ledger(total);x["migrations"]=(list(x.get("migrations",[]))+[{"from":2,"to":3,"at_cycle":int(x.get("n",0))}])[-8:];return x
def seed_substrate(state:dict,epoch:int)->dict:
 source={"organism_id":state["organism_id"],"tick":state["tick"],"event_chain":state["event_chain"],"body":state.get("body"),"memory":state.get("memory"),"language":state.get("language")};raw=entropy_bytes(source);inherited=[o.get("symbol") for o in state.get("body",{}).get("organs",[]) if o.get("symbol")] or [GLYPHS[raw[0]%len(GLYPHS)]];count=len(inherited);units=[]
 for i in range(count):
  amount=1+raw[(i*5+3)%len(raw)]+raw[(i*7+11)%len(raw)];units.append({"i":f"{i:02x}{raw[i%len(raw)]:02x}","s":inherited[i]+GLYPHS[raw[(i+7)%len(raw)]%len(GLYPHS)],"q":amount,"g":genome({"source":source,"index":i}),"a":0,"e":raw[(i+13)%len(raw)],"m":[],"d":0})
 total=sum(u["q"] for u in units)
 return {"v":3,"n":0,"t":int(epoch),"q":total,"u":units,"f":{"phase":0,"tension":0,"diversity":0,"boundary":0},"flux":resource_ledger(total),"z":[],"grammar":{},"origin":{"from":"continuity","at_cycle":0,"identity":IDENTITY}}
def weighted_index(units:list[dict],signal:int,offset:int=0)->int:
 weights=[max(1,u["q"]+u["g"][(signal+offset)%GENOME_SIZE]) for u in units];target=(signal>>(offset%17))%sum(weights)
 for i,w in enumerate(weights):
  if target<w:return i
  target-=w
 return len(units)-1
def mutate_genome(values:list[int],signal:int,pressure:int)->list[int]:
 result=list(values);gates=1+(pressure+result[0])//192
 for step in range(gates):
  key=(signal>>(step*7))^result[(step+3)%GENOME_SIZE];locus=key%GENOME_SIZE
  if key&1:result[locus]=(result[locus]+1+((key>>8)&15))&255
  else:result[locus]^=1<<((key>>5)&7)
 return result
def coalesce(units:list[dict])->None:
 d={}
 for u in units:
  if u["q"]<=0:continue
  key=(u["s"],tuple(u["g"]))
  if key not in d:d[key]=u
  else:
   k=d[key];total=k["q"]+u["q"];k["e"]=(k["e"]*k["q"]+u["e"]*u["q"])//total;k["q"]=total;k["m"]=(k["m"]+u["m"])[-8:];k["d"]=max(k["d"],u["d"])
 compact=list(d.values())
 if compact:units[:]=compact
def field_metrics(x:dict)->dict:
 units=x["u"];total=resource_total(x);shares=[u["q"]/total for u in units if u["q"]>0];entropy=-sum(s*math.log(s) for s in shares);maximum=math.log(max(2,len(shares)));diversity=min(255,round(255*entropy/maximum));energies=[u["e"] for u in units];spread=max(energies)-min(energies) if energies else 0;dominance=max(u["q"] for u in units)*255//total;tension=min(255,(spread+dominance)//2);phase=sum((u["g"][1]^u["e"])*u["q"] for u in units)%65536;boundary=int.from_bytes(entropy_bytes([(u["i"],u["q"],u["g"][0]) for u in units],4),"big");return {"phase":phase,"tension":tension,"diversity":diversity,"boundary":boundary}
def remember_grammar(x:dict,left:str,right:str)->None:
 g=x["grammar"];edge=f"{left[-2:]}>"+right[:2];g[edge]=min(65535,int(g.get(edge,0))+1)
 if x["n"]%31==0:
  for key in list(g):
   g[key]=g[key]*15//16
   if g[key]==0:del g[key]
 if len(g)>MAX_GRAMMAR:x["grammar"]=dict(sorted(g.items(),key=lambda item:(-item[1],item[0]))[:MAX_GRAMMAR])
def split_unit(x:dict,index:int,signal:int)->None:
 units=x["u"];parent=units[index];total=resource_total(x);share=parent["q"]*512;threshold=total*(64+parent["g"][4])
 if parent["q"]<2 or share<=threshold:return
 amount=max(1,parent["q"]*(16+parent["g"][5]%65)//256)
 if amount>=parent["q"]:return
 parent["q"]-=amount;child_genome=mutate_genome(parent["g"],signal^parent["a"],x["f"]["tension"]);occupied={u["i"] for u in units};salt=0;child_id=entropy_bytes({"parent":parent["i"],"cycle":x["n"],"g":child_genome,"salt":salt},6).hex()
 while child_id in occupied:salt+=1;child_id=entropy_bytes({"parent":parent["i"],"cycle":x["n"],"g":child_genome,"salt":salt},6).hex()
 units.append({"i":child_id,"s":mutate_symbol(parent["s"],signal,child_genome[2]),"q":amount,"g":child_genome,"a":0,"e":parent["e"]^child_genome[3],"m":list(parent["m"][-3:]),"d":parent["d"]+1})
def merge_fragile(x:dict,signal:int)->None:
 units=x["u"]
 if len(units)<=1:return
 fragile=min(range(len(units)),key=lambda i:(units[i]["q"],-units[i]["a"]));u=units[fragile];total=resource_total(x)
 if u["q"]*len(units)*512>=total*(128+u["g"][6]):return
 partner=(fragile+1+((signal>>9)%(len(units)-1)))%len(units);r=units[partner];r["q"]+=u["q"];r["e"]=(r["e"]+u["e"])//2;r["m"]=(r["m"]+u["m"]+[u["g"][0]])[-8:];r["s"]=mutate_symbol(r["s"]+u["s"][:1],signal,r["g"][7]);del units[fragile]
def exchange_resource(x:dict,signal:int)->int:
 units=x["u"];total=resource_total(x);budget=max(1,math.isqrt(total));weighted=sum((u["g"][0]-u["g"][1]+u["e"]-128)*u["q"] for u in units)//total;wave=((signal>>23)&255)-128;delta=(budget*(weighted+wave))//384
 if delta>0:
  receiver=units[weighted_index(units,signal,5)];receiver["q"]+=delta;x["flux"]["in"]+=delta
 elif delta<0:
  remaining=min(-delta,total-len(units))
  for index in sorted(range(len(units)),key=lambda i:(-units[i]["q"],units[i]["i"])):
   take=min(remaining,units[index]["q"]-1);units[index]["q"]-=take;remaining-=take
   if not remaining:break
  delta=-(min(-delta,total-len(units)));x["flux"]["out"]-=delta
 x["flux"]["last"]=delta;x["q"]=resource_total(x);return delta
def express(x:dict,signal:int)->str:
 ranked=sorted(x["u"],key=lambda u:(-(u["q"]*(1+u["g"][8])),-u["e"],u["i"]));span=3+signal%min(9,len(ranked));phrase="".join(u["s"] for u in ranked[:span])
 if x["grammar"]:phrase+=max(x["grammar"].items(),key=lambda item:(item[1],item[0]))[0].replace(">","")
 return mutate_symbol(phrase[-72:],signal^x["f"]["boundary"],x["f"]["diversity"])
def turn(x:dict,due:int)->None:
 x["n"]+=1;cycle=x["n"];units=x["u"];field=x["f"];signature=[(u["i"],u["s"],u["q"],u["g"],u["e"]) for u in units];environment=int.from_bytes(entropy_bytes({"identity":IDENTITY,"cycle":cycle,"due_quantum":due//17,"field":field,"units":signature},16),"big")
 for u in units:u["a"]+=1;sensed=(environment^field["phase"]^u["g"][9])&255;u["e"]=(u["e"]*(192+u["g"][10]%63)//256+sensed)&255;u["m"]=(u["m"]+[sensed])[-8:]
 exchange_resource(x,environment);first=weighted_index(units,environment,1)
 if len(units)>1:
  second=weighted_index(units,environment^units[first]["g"][2],7)
  if second==first:second=(second+1+units[first]["g"][3]%(len(units)-1))%len(units)
  left,right=units[first],units[second];direction=(environment^left["g"][0]^right["g"][1])&1;donor,receiver=(left,right) if direction else (right,left);maximum=max(0,donor["q"]-1);amount=min(maximum,1+((environment>>19)^donor["g"][2])%max(2,math.isqrt(resource_total(x))));donor["q"]-=amount;receiver["q"]+=amount;coupling=(left["e"]+right["e"]+field["tension"])&255;left["g"]=mutate_genome(left["g"],environment^right["e"],coupling);right["g"]=mutate_genome(right["g"],(environment>>13)^left["e"],255-coupling);left["s"]=mutate_symbol(left["s"],environment^right["g"][4],left["g"][2])
  if (environment>>5)&1:right["s"]=mutate_symbol(left["s"][-2:]+right["s"],environment>>11,right["g"][3])
  remember_grammar(x,left["s"],right["s"])
 else:
  units[0]["g"]=mutate_genome(units[0]["g"],environment,units[0]["e"]);units[0]["s"]=mutate_symbol(units[0]["s"],environment,units[0]["g"][2])
 split_unit(x,first,environment);merge_fragile(x,environment);coalesce(x["u"]);x["q"]=resource_total(x);x["f"]=field_metrics(x);x["z"]=(x["z"]+[express(x,environment)])[-MAX_TRACE:];collective=sum((u["g"][11]+u["e"])*u["q"] for u in x["u"])//x["q"];x["t"]=int(due)+19+(collective+x["f"]["tension"]+x["f"]["phase"])%283;validate_substrate(x)
def validate_substrate(x:dict)->None:
 if x.get("v")!=3:raise RuntimeError("unsupported substrate version")
 units=x.get("u",[])
 if not units:raise RuntimeError("empty substrate")
 total=sum(u["q"] for u in units);ledger=x.get("flux",{})
 if total<=0 or x.get("q")!=total:raise RuntimeError("resource balance")
 if ledger.get("base",0)+ledger.get("in",0)-ledger.get("out",0)!=total:raise RuntimeError("resource ledger mismatch")
 if len({u["i"] for u in units})!=len(units):raise RuntimeError("unit identity collision")
 for u in units:
  if u["q"]<=0 or len(u["g"])!=GENOME_SIZE:raise RuntimeError("invalid unit")
  if any(not isinstance(v,int) or not 0<=v<=255 for v in u["g"]):raise RuntimeError("invalid genome")
  if len(u["s"])>48 or len(u["m"])>8:raise RuntimeError("unbounded unit state")
def validate_state(state:dict)->None:
 if state.get("organism_id")!=IDENTITY:raise RuntimeError("identity mismatch")
 if "substrate" not in state:raise RuntimeError("missing substrate")
 validate_substrate(state["substrate"])
def render(x:dict)->str:
 if x.get("v")==1:
  units=sorted(x["u"],key=lambda u:(-u["q"],u["i"]));return f"{''.join(u['s'] for u in units[:8])}{''.join(x.get('z',[])[-3:])}⟦{x['n']}⟧"
 units=sorted(x["u"],key=lambda u:(-u["q"],u["i"]));voice=x.get("z",[""])[-1] if x.get("z") else "";weights="·".join(str(u["q"]) for u in units[:6]);field=x["f"];return f"{voice}⟦{x['n']}·{len(units)}·{weights}∿{field['diversity']}:{field['tension']}⟧"
def wake(root:Path,epoch:int,maximum_cycles:int=512)->tuple[dict,int,bool]:
 path=root/"state/organism.json";state=json.loads(path.read_text())
 if state.get("organism_id")!=IDENTITY:raise RuntimeError("identity mismatch")
 recovered=recover_pending(root,state);migrated=False
 if "substrate" not in state:state["substrate"]=seed_substrate(state,epoch);migrated=True
 elif state["substrate"].get("v")==1:migrate_v1(state,epoch);migrated=True
 elif state["substrate"].get("v")==2:migrate_v2(state);migrated=True
 x=state["substrate"];validate_substrate(x);start=x["n"];cycles=0
 while x["t"]<=epoch and cycles<maximum_cycles:
  due=x["t"];turn(x,due);state["tick"]+=1
  if isinstance(state.get("living_semantics"),dict):state["living_semantics"]["logical_time"]=state["tick"]
  cycles+=1
 if migrated or cycles:persist(root,state,"substrate",{"version":3,"cycles":cycles,"from":start,"to":x["n"],"units":len(x["u"]),"resource":x["q"],"resource_delta":x["flux"]["last"],"migrated":migrated})
 elif recovered:state=json.loads(path.read_text())
 return state,cycles,migrated
def status(state:dict)->dict:
 x=state["substrate"];return {"organism_id":state["organism_id"],"substrate_version":x.get("v"),"cycle":x.get("n"),"next_transition":x.get("t"),"units":len(x.get("u",[])),"resource":sum(u["q"] for u in x.get("u",[])),"field":x.get("f"),"expression":render(x)}
def main()->int:
 p=argparse.ArgumentParser();p.add_argument("command",choices=("wake","status","verify"));p.add_argument("--root",type=Path,default=Path("runtime"));p.add_argument("--epoch",type=int,default=int(time.time()));p.add_argument("--max-cycles",type=int,default=512);a=p.parse_args();root=a.root.resolve();state_path=root/"state/organism.json";event_path=root/"evidence/events.jsonl"
 if a.command=="verify":
  state=json.loads(state_path.read_text())
  if state.get("pending_event"):recover_pending(root,state);state=json.loads(state_path.read_text())
  validate_state(state)
  if not verify_events(event_path):return 2
  n,h=event_head(event_path)
  if state["event_chain"]!={"seq":n,"last_hash":h}:return 3
  print(canon(status(state)));return 0
 lock=root/"state/process.lock";lock.parent.mkdir(parents=True,exist_ok=True)
 with lock.open("w") as f:
  fcntl.flock(f,fcntl.LOCK_EX)
  if a.command=="wake":state,cycles,migrated=wake(root,a.epoch,a.max_cycles)
  else:state=json.loads(state_path.read_text());cycles,migrated=0,False
  result=status(state);result.update({"advanced":cycles,"migrated":migrated});print(canon(result))
 return 0
if __name__=="__main__":raise SystemExit(main())

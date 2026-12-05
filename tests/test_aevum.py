import copy,json,tempfile,unittest
from pathlib import Path
import aevum
class AevumTests(unittest.TestCase):
 def fixture(self):
  state={"organism_id":aevum.IDENTITY,"tick":2877,"event_chain":{"seq":0,"last_hash":"0"*64},"living_semantics":{"logical_time":2877},"body":{"organs":[{"symbol":g} for g in aevum.GLYPHS[:10]]},"memory":{},"language":{}};state["substrate"]=aevum.seed_substrate(state,1000);return state
 def test_identity_and_resource_survive_long_development(self):
  state=self.fixture();x=state["substrate"];starting={u["i"]:tuple(u["g"]) for u in x["u"]};due=x["t"];delays=set()
  for _ in range(1500):before=due;aevum.turn(x,due);due=x["t"];delays.add(due-before)
  aevum.validate_substrate(x);self.assertEqual(aevum.RESOURCE,sum(u["q"] for u in x["u"]));self.assertEqual(1500,x["n"]);self.assertGreater(len(delays),10);self.assertTrue(any(tuple(u["g"])!=starting.get(u["i"]) for u in x["u"]));self.assertGreater(len(x["grammar"]),0);self.assertGreater(len(x["z"]),0)
 def test_replay_is_deterministic(self):
  left=self.fixture()["substrate"];right=copy.deepcopy(left)
  for _ in range(300):aevum.turn(left,left["t"]);aevum.turn(right,right["t"])
  self.assertEqual(left,right)
 def test_v1_migration_preserves_same_individual_and_resources(self):
  state=self.fixture();state["substrate"]={"v":1,"n":9,"t":1000,"u":[{"i":f"u{i}","s":aevum.GLYPHS[i],"q":512,"p":i+1} for i in range(8)],"z":["●◇"]};x=aevum.migrate_v1(state,1000);self.assertEqual(aevum.IDENTITY,state["organism_id"]);self.assertEqual(2,x["v"]);self.assertEqual(9,x["n"]);self.assertEqual(aevum.RESOURCE,sum(u["q"] for u in x["u"]));aevum.validate_substrate(x)
 def test_wake_persists_a_verified_continuity_extension(self):
  state=self.fixture()
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);(root/"state").mkdir();(root/"evidence").mkdir();anchor={"event_count":0,"last_hash":"0"*64,"organism_id":aevum.IDENTITY,"schema":"test","tick":state["tick"]};(root/"state/organism.json").write_text(json.dumps(state));(root/"evidence/continuity-anchor.json").write_text(json.dumps(anchor));(root/"evidence/events.jsonl").write_text("");updated,cycles,_=aevum.wake(root,2500,32);self.assertGreater(cycles,0);self.assertLessEqual(cycles,32);self.assertEqual(aevum.IDENTITY,updated["organism_id"]);self.assertTrue(aevum.verify_events(root/"evidence/events.jsonl"));n,h=aevum.event_head(root/"evidence/events.jsonl");self.assertEqual(updated["event_chain"],{"seq":n,"last_hash":h})
 def test_interpreter_has_no_external_model_dependency(self):
  import ast
  allowed={"argparse","fcntl","hashlib","json","math","os","tempfile","time","pathlib","typing","__future__"};tree=ast.parse(Path(aevum.__file__).read_text());imported=set()
  for node in ast.walk(tree):
   if isinstance(node,ast.Import):imported.update(alias.name.split('.')[0] for alias in node.names)
   elif isinstance(node,ast.ImportFrom) and node.module:imported.add(node.module.split('.')[0])
  self.assertLessEqual(imported,allowed)
if __name__=="__main__":unittest.main()

"""Check discovery, the Python boundary, a clean CLI install and published schemas."""
import inspect
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "skills/motionlab/scripts"))
import motionlab
import example
import ml_core
from review import read_preview
try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None


def request(method, **params):
    return dict(apiVersion=1,method=method,params=params)


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        subprocess.run([sys.executable,"-B","-S",str(ROOT/"install.py"),"--home","clean"],
                       cwd=cls.folder,check=True,capture_output=True)
        cls.script = cls.folder/"clean/skills/motionlab/scripts/motionlab.py"
        example.generate(cls.folder/"sample")
        cls.model = str(cls.folder/"sample/current.glb")

    def cli(self, *args, data=None, status=0):
        proc = subprocess.run([sys.executable,"-B","-S",str(self.script),*args],cwd=self.folder,
                              input=data,capture_output=True)
        self.assertEqual(proc.returncode,status,proc.stderr or proc.stdout)
        self.assertFalse(proc.stderr)
        return json.loads(proc.stdout)

    def test_discovery_matches_install_and_docs(self):
        cap = motionlab.capabilities()
        self.assertEqual(cap,self.cli("capabilities","--json"))
        self.assertEqual(cap,json.loads((ROOT/"docs/api.json").read_text()))
        self.assertEqual(cap["version"],json.loads((ROOT/".codex-plugin/plugin.json").read_text())["version"])
        local = {k:v for k,v in cap["methods"].items() if v["runtime"]=="local"}
        self.assertEqual(set(local),set(motionlab.HANDLERS))
        for name,spec in local.items():
            sig = inspect.signature(motionlab.HANDLERS[name])
            sig.bind(**spec["example"])
            sig.bind(**{key:None for key in spec["params"]["properties"]})
        for name in ("request","response","review"):
            self.assertEqual(motionlab.schema(name),self.cli("schema",name))
            self.assertEqual(motionlab.schema(name),json.loads((ROOT/f"docs/{name}.schema.json").read_text()))
        cap["methods"].clear()
        self.assertTrue(motionlab.capabilities()["methods"])

    def test_inspect_parity(self):
        req = request("model.inspect",glb=self.model)
        api = motionlab.call(req)
        self.assertTrue(api["ok"])
        self.assertEqual(api,self.cli("call","-",data=json.dumps(req).encode()))
        self.assertEqual(api["result"],self.cli("inspect",self.model))

    def test_strict_request_errors(self):
        for req,code in [
            (None,"invalid_request"), ({}, "invalid_request"),
            (dict(request("model.inspect"),extra=0),"invalid_request"),
            (dict(request("model.inspect"),apiVersion=True),"unsupported_version"),
            (request("unknown"),"unknown_method"), (request("motion.play"),"wrong_runtime"),
            (request("model.inspect"),"invalid_params"),
            (request("model.inspect",glb=self.model,overwrite=True),"invalid_params"),
            (request("preview.create",glb=self.model,output="unused.html",frame=True),"invalid_params"),
            (request("preview.create",glb=self.model,output="unused.html",clip=["Walk","Walk"]),"invalid_params"),
            (request("model.inspect",glb=self.model+".missing"),"not_found")
        ]:
            with self.subTest(req=req):
                self.assertEqual(motionlab.call(req)["error"]["code"],code)
        for payload in (b'{',b'{"method":"a","method":"b"}',b'NaN',b'x'*1048577):
            self.assertEqual(self.cli("call",data=payload,status=2)["error"]["code"],"invalid_request")

    def test_file_roundtrip(self):
        out = self.folder/"preview.html"
        req = request("preview.create",glb=self.model,output=str(out),frame=15,clip=["Walk"])
        preview = motionlab.call(req)
        self.assertTrue(preview["ok"])
        saved = out.read_bytes()
        self.assertEqual(motionlab.call(req)["error"]["code"],"output_exists")
        self.assertEqual(out.read_bytes(),saved)
        import re
        state = dict(version=3,preview=re.search(rb'id="motion-([0-9a-f]+)"',saved)[1].decode(),
                     source=preview["result"]["sha256"],reference=None,paused=True,
                     motion="Walk",frames=30,seconds=.5,frame=15,view="full",variant="B",
                     offset=[0,0],turn=.62,tilt=.18,zoom=1,viewport=[840,480])
        replay = request("review.replay",preview=str(out),glb=self.model,state=state)
        report = motionlab.call(replay)
        self.assertTrue(report["result"]["verifiedCurrent"])
        revision = request("review.revise",**replay["params"],candidate=str(self.folder/"sample/correction.glb"),
                           output=str(self.folder/"revised.html"))
        revised = motionlab.call(revision)
        self.assertTrue(revised["ok"],revised)
        self.assertEqual(revised["result"]["frame"],15)
        state["frame"] = 2
        self.assertEqual(motionlab.call(replay)["error"]["code"],"invalid_data")
        if Draft202012Validator:
            validator = Draft202012Validator(motionlab.schema("response"))
            for reply in (preview,report,revised,motionlab.call(req),motionlab.call(request("model.inspect",glb=self.model))):
                validator.validate(reply)

    def test_legacy_review_replay(self):
        source = self.folder/"source.html"
        legacy = self.folder/"legacy.html"
        ml_core.preview(Path(self.model),source,clip=["Walk"])
        info, data, _ = read_preview(source)
        info["reviewVersion"] = 2
        legacy.write_bytes(ml_core.render(info,data))
        key = read_preview(legacy)[2]
        state = dict(version=2,preview=key,source=info["sha"],reference=None,
                     paused=True,motion="Walk",frames=30,seconds=.5,frame=15,
                     view="full",variant="B",offset=[0,0],turn=.62,tilt=.18,
                     zoom=1,viewport=[840,480])
        report = motionlab.call(request("review.replay",preview=str(legacy),state=state))
        self.assertTrue(report["ok"],report)
        self.assertEqual(report["result"]["notes"],[])
        self.assertEqual(report["result"]["frame"],15)
        if Draft202012Validator:
            Draft202012Validator(motionlab.schema("review")).validate(state)

    def test_marker_failure_is_still_a_result(self):
        data = dict(fps=30,markers={"heel":[[0,0,0],[.01,0,0]]},bones=[],plants=[["heel",0,1]])
        path = self.folder/"markers.json"
        path.write_text(json.dumps(data))
        req = request("markers.audit",clip=str(path))
        response = motionlab.call(req)
        self.assertTrue(response["ok"],response)
        self.assertFalse(response["result"]["passed"])
        self.assertEqual(response["result"],self.cli("audit",str(path),status=1))
        if Draft202012Validator:
            Draft202012Validator(motionlab.schema("response")).validate(response)

    @unittest.skipUnless(Draft202012Validator,"Optional jsonschema test dependency")
    def test_schemas_and_examples(self):
        for name in ("request","response","review"):
            Draft202012Validator.check_schema(motionlab.schema(name))
        validator = Draft202012Validator(motionlab.schema("request"))
        for name,method in motionlab.capabilities()["methods"].items():
            validator.validate(request(name,**method["example"]))
        for page in json.loads((ROOT/"guide/lessons.json").read_text(encoding="utf-8")):
            exercise = page["exercise"]
            validator.validate(request("session.show",**exercise["view"]))
            for command in exercise["prepare"]:
                validator.validate(dict(apiVersion=1,**command))
        self.assertFalse(validator.is_valid(request("model.inspect",glb="a",extra=True)))


if __name__=="__main__":
    unittest.main()

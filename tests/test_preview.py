"""Exercise the same installed copy an agent receives, outside the checkout."""
import base64
import gzip
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run(folder, script, *args, status=0):
    p = subprocess.run([sys.executable, "-B", "-S", str(script), *args], cwd=folder, capture_output=True)
    if p.returncode != status:
        raise AssertionError((p.returncode, p.stdout, p.stderr))
    return (p.stderr if status else p.stdout).decode()


def unpack(page):
    payload = re.search(rb"atob\('([A-Za-z0-9+/=]+)'\)",page)[1]
    raw = gzip.decompress(base64.b64decode(payload))
    length, = struct.unpack_from("<I",raw)
    return json.loads(raw[4:4+length]), raw[4+length:]


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        run(cls.folder, ROOT/"install.py", "--home", "local home")
        scripts = cls.folder/"local home"/"skills"/"motionlab"/"scripts"
        cls.cli = scripts/"motionlab.py"
        run(cls.folder, scripts/"example.py", "sample")
        cls.current = "sample/current.glb"
        cls.full = ["--metadata","sample/plan.json","--reference","sample/reference.glb"]

    def preview(self, name, *args, status=0):
        return json.loads(run(self.folder,self.cli,"preview",self.current,"-o",name,*args,status=status))

    def test_one_file_and_no_plan(self):
        result = self.preview("plain.html")
        page = (self.folder/"plain.html").read_bytes()
        header,geom = unpack(page)
        self.assertEqual(result["support"],{"Walk":"unknown","Salute":"unknown"})
        self.assertIsNone(header["reference"])
        self.assertEqual(len(header["mapping"]),16)
        self.assertEqual(struct.unpack_from("<II",geom)[1],3*result["triangles"])
        self.assertLess(len(page),1_000_000)
        self.assertNotIn(b"file://",page)
        self.assertNotIn(b"https://",page)
        self.assertNotIn(str(self.folder).encode(),page)

    def test_frame_and_variant(self):
        report = self.preview("pair.html",*self.full,"--clip","Walk","--frame","15","--variant","A","--camera","feet")
        info, _ = unpack((self.folder/"pair.html").read_bytes())
        self.assertEqual(info["start"],dict(frame=15,view="feet",variant="A"))
        self.assertEqual(report["clips"],["Walk"])
        self.assertTrue(info["clips"][0]["reference"])
        self.assertEqual(info["clips"][0]["plants"],[["L",0,15],["R",15,30]])
        self.assertEqual(info["clips"][0]["frames"],30)

    def test_paused_selection(self):
        self.preview("review.html",*self.full)
        page = (self.folder/"review.html").read_bytes()
        info, _ = unpack(page)
        state = dict(version=3,preview=re.search(rb'id="motion-([0-9a-f]+)"',page)[1].decode(),
                     source=info["sha"],reference=info["reference"],paused=True,
                     frame=15,frames=30,seconds=.5,view="iso",motion="Walk",variant="B",
                     turn=1.22,tilt=.3,zoom=2,offset=[0,-.04],viewport=[800,480])

        def replay(fields, status=0, glb=self.current):
            payload = {"modelContent":dict(state,**fields)}
            (self.folder/"state.json").write_text(json.dumps(payload),encoding="utf-8")
            return json.loads(run(self.folder,self.cli,"replay","review.html","--state","state.json",
                                  "--glb",glb,status=status))

        report = replay({"plannedSupport":["R"],"camera":"ignored"})
        self.assertEqual(report["plannedSupport"],["L","R"])
        self.assertEqual(report["camera"],"Isometric")
        self.assertEqual(report["offset"],[0,-.04])
        self.assertTrue(report["verifiedCurrent"])
        self.assertFalse(report["verifiedReference"])
        self.assertNotIn("output",report)
        self.assertIsNone(replay({"variant":"A"})["plannedSupport"])
        self.assertIn("changed",replay({},2,"sample/reference.glb")["error"])
        for changes, expected in [
                ({"version":1},"legacy"), ({"paused":False},"moving"),
                ({"preview":"other"},"another preview"), ({"source":"changed"},"hashes"),
                ({"frame":16},"timestamp"), ({"frame":-1},"bounds"),
                ({"tilt":-1},"orbit"), ({"zoom":5},"zoom"), ({"view":"unknown"},"camera"),
                ({"offset":[2,0]},"offset"), ({"viewport":[1,0]},"viewport"),
                ({"mode":"bogus"},"comparison"), ({"variant":"A","mode":"changes"},"comparison"),
                ({"decision":"publish"},"decision"), ({"notes":[{}]*9},"Maximum"),
                ({"notes":[{"text":"no pin"}]},"surface"),
                ({"notes":[{"pin":{"triangle":0},"text":"x"*241}]},"240"),
                ({"notes":[dict(state,pin={"triangle":0},text="test",frame=31)]},"bounds"),
                ({"pin":{"triangle":0,"bary":[1,1,1]}},"surface"),
                ({"pin":{"triangle":0,"bary":[1,0,0],"jointIndex":0,"joint":"fake"}},"joint")]:
            with self.subTest(changes=changes):
                self.assertIn(expected,replay(changes,2)["error"])

    def test_revise_checks_mesh_and_resets_decision(self):
        self.preview("v3.html","--grid-mm","8",*self.full)
        page = (self.folder/"v3.html").read_bytes()
        info,_ = unpack(page)
        state = dict(version=3,preview=re.search(rb'id="motion-([0-9a-f]+)"',page)[1].decode(),
                     source=info["sha"],reference=info["reference"],paused=True,mode="overlay",
                     frame=15,frames=30,seconds=.5,view="iso",motion="Salute",variant="B",
                     turn=1.22,tilt=.3,zoom=2,offset=[0,0],viewport=[800,480],decision="accept")
        (self.folder/"rev.json").write_text(json.dumps(state))
        def revise(path, status):
            return json.loads(run(self.folder,self.cli,"revise","v3.html","--state","rev.json",
                              "--glb",self.current,"--candidate",path,"-o","new.html",status=status))
        blob = bytearray((self.folder/"sample/correction.glb").read_bytes())
        offset = 28+struct.unpack_from("<I",blob,12)[0]
        struct.pack_into("<f",blob,offset,.0001)
        (self.folder/"changed.glb").write_bytes(blob)
        self.assertIn("mesh",revise("changed.glb",2)["error"])
        self.assertFalse((self.folder/"new.html").exists())
        report = revise("sample/correction.glb",0)
        self.assertIsNone(report["decision"])
        self.assertEqual(report["reference"],info["sha"])
        self.assertEqual(report["frame"],15)
        new,_ = unpack((self.folder/"new.html").read_bytes())
        self.assertTrue(new["trackA"])
        self.assertIsNone(new["clips"][0]["plants"])

    def test_clustering_and_standalone(self):
        r = self.preview("reduced.html","--grid-mm","40","--standalone")
        self.assertLess(r["triangles"],r["original_triangles"])
        self.assertTrue((self.folder/"reduced.html").read_bytes().startswith(b"<!doctype html>"))

    def test_unknowns_and_originals(self):
        source = (self.folder/self.current).read_bytes()
        for opts, expected in [(["--frame","32"],"Frame"),(["--clip","Missing"],"Unknown"),
                               (["--variant","A"],"requires"),(["--fps","-1"],"rate"),(["--fps","0"],"rate"),
                               (["--metadata","sample/plan.json","--fps","60"],"mismatch")]:
            self.assertIn(expected,self.preview("fail.html",*opts,status=2)["error"])
            self.assertFalse((self.folder/"fail.html").exists())
        self.assertEqual(source,(self.folder/self.current).read_bytes())
        target = self.folder/"keep.html"
        target.write_bytes(b"keep")
        self.preview(target.name,status=2)
        self.assertEqual(target.read_bytes(),b"keep")

    def test_rig_mismatch(self):
        previous = (self.folder/"sample/reference.glb").read_bytes()
        (self.folder/"other.glb").write_bytes(previous.replace(b'hand.L',b'hand.X'))
        self.assertIn("Incompatible rig", self.preview("bad.html","--reference","other.glb",status=2)["error"])

    def test_inline_size(self):
        # Exercise the cap using a valid GLB without changing its animation.
        current = (self.folder/self.current).read_bytes()
        doc_size, = struct.unpack_from("<I",current,12)
        doc = json.loads(current[20:20+doc_size])
        import random
        doc["animations"][0]["name"] = random.Random(21).randbytes(800000).hex()
        header = json.dumps(doc).encode()
        header += b' '*(-len(header)%4)
        blob = current[20+doc_size:]
        large = struct.pack("<4sIIII",b"glTF",2,20+len(header)+len(blob),len(header),0x4e4f534a)+header+blob
        (self.folder/"large.glb").write_bytes(large)
        err = run(self.folder,self.cli,"preview","large.glb","-o","big.html",status=2)
        self.assertIn("Inline preview",err)
        self.assertFalse((self.folder/"big.html").exists())

    def test_metadata_is_data(self):
        plan = json.loads((self.folder/"sample/plan.json").read_text())
        plan["clips"][0]["label"] = "</script><script>unexpected()</script>"
        (self.folder/"test.json").write_text(json.dumps(plan))
        self.preview("escaped.html","--metadata","test.json")
        self.assertNotIn("unexpected()", (self.folder/"escaped.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

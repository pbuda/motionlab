"""Run with python -B -m unittest -v test_audit_motion in this directory."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "motionlab" / "scripts"
sys.path.insert(0,str(SCRIPTS))
from audit_motion import audit


def clip():
    return dict(fps=48, loop=True,
                markers={"heel": [[0, 0, 0] for _ in range(4)],
                         "knee": [[0, 0, .5], [.3, 0, .4], [.4, .3, 0], [0, 0, .5]]},
                bones=[["knee", "heel", .5]], plants=[["heel", 0, 2]])


def errors(result):
    return {entry["kind"]: entry for entry in result["checks"] if not entry["passed"]}


class MotionTests(unittest.TestCase):
    def test_articulated_loop(self):
        result = audit(clip(), clip(), ["heel", "knee"])
        self.assertTrue(result["passed"])
        self.assertEqual(len(result["checks"]), 6)
        self.assertEqual(result, audit(clip(), clip(), ["heel", "knee"]))

    def test_bone_error_compares_to_bind_even_with_constant_length(self):
        c = clip()
        c["bones"][0][2] = .52
        self.assertAlmostEqual(errors(audit(c))["bone"]["error_mm"], 20.)
        self.assertTrue(audit(c, bone_mm=20.)["passed"])

    def test_plant_pairwise_diameter_is_inclusive_and_3d(self):
        c = clip()
        c["markers"]["heel"][1][2], c["markers"]["heel"][2][2] = -.003, .003
        failure = errors(audit(c, bone_mm=4.))["plant"]
        self.assertEqual(failure["frames"], [1, 2])
        self.assertAlmostEqual(failure["error_mm"], 6.)
        c["plants"][0][2] = 1
        self.assertTrue(audit(c, bone_mm=4.)["passed"])

    def test_seam_requires_duplicate_only_on_loop(self):
        c = clip()
        c["markers"]["knee"][-1] = [0, .3, .4]
        self.assertEqual(errors(audit(c))["seam"]["frames"], [0, 3])
        c["loop"] = False
        self.assertTrue(audit(c)["passed"])

    def test_lock_distinguishes_same_length_same_time_different_pose(self):
        c = clip()
        c["markers"]["knee"][1] = [0, .3, .4]
        self.assertTrue(audit(c, clip(), ["heel"])["passed"])
        self.assertEqual(errors(audit(c, clip(), ["knee"]))["lock"]["frames"], [1])
        for reference in (None, dict(clip(), fps=24), dict(clip(), loop=False)):
            with self.assertRaises(ValueError):
                audit(c, reference, ["knee"])

    def test_same_checks_allows_new_bind_lengths(self):
        c = clip()
        c["bones"] = [["heel", "knee", 1.]]
        c["markers"]["knee"] = [[2*v for v in p] for p in c["markers"]["knee"]]
        self.assertTrue(audit(c, clip(), same_checks=True)["passed"])
        self.assertTrue(audit(c, clip(), ["heel"], same_checks=True)["passed"])
        with self.assertRaises(ValueError):
            audit(c, same_checks=True)
        with self.assertRaises(ValueError):
            audit(c, clip(), ["heel", "heel"], same_checks=True)

    def test_same_checks_rejects_reduced_or_duplicate_coverage(self):
        extra = dict(clip()["markers"], toe=[[0,0,0]]*4)
        for changes in (dict(bones=[]), dict(plants=[]), dict(markers=extra),
                        dict(plants=[["heel", 0, 1]]),
                        dict(plants=clip()["plants"] * 2),
                        dict(bones=clip()["bones"] + [["heel","knee",.5]])):
            c = dict(clip(), **changes)
            with self.subTest(changes=changes):
                self.assertTrue(audit(c, clip(), ["heel"])["passed"])
                for obj, ref in ((c, clip()), (clip(), c)):
                    with self.assertRaises(ValueError):
                        audit(obj, ref, ["heel"], same_checks=True)
        with self.assertRaises(ValueError):
            audit(dict(clip(),loop=False), clip(), same_checks=True)

    def test_invalid_inputs(self):
        for key, value in [("fps", True), ("loop", 1), ("markers", {"x": [[1, 2], [1, 2]]}),
                           ("bones", [["knee", "heel", -1]]), ("plants", [["heel", 3, 0]]),
                           ("plants", [["unknown", 1, 2]]), ("plants", [["heel", 0, 4]])]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                audit(dict(clip(), **{key: value}))
        for invalid in [True, float("nan"), float("inf"), None, "3"]:
            c = clip()
            c["markers"]["knee"][0][0] = invalid
            with self.assertRaises(ValueError):
                audit(c)
        with self.assertRaises(ValueError):
            audit(clip(), plant_mm=float("nan"))
        c = clip()
        c["markers"]["heel"].pop()
        with self.assertRaises(ValueError):
            audit(c)

    def test_cli_json_and_status(self):
        folder = SCRIPTS
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "motion.json"
            ref = Path(temp) / "reference.json"
            ref.write_text(json.dumps(clip()), encoding="utf-8-sig")
            c = clip()
            for code, position in [(0, .3), (1, -.3), (2, "invalid")]:
                c["markers"]["knee"][1][0] = position
                path.write_text(json.dumps(c), encoding="utf-8")
                cmd = [sys.executable, "-B", str(folder/"audit_motion.py"), str(path),
                       "--reference", str(ref), "--lock", "heel", "--lock", "knee"]
                result = subprocess.run(cmd, capture_output=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(json.loads(result.stdout)["passed"], code == 0)
            for altered in [json.dumps(dict(clip(), plants=[])),
                            json.dumps(clip()).replace('"fps":', '"fps": 12, "fps":')]:
                path.write_text(altered, encoding="utf-8")
                default = subprocess.run(cmd, capture_output=True)
                self.assertEqual(default.returncode, 0)
                strict = subprocess.run(cmd+["--same-checks"], capture_output=True)
                self.assertEqual(strict.returncode, 2)
                self.assertFalse(json.loads(strict.stdout)["passed"])
            path.write_text(json.dumps(clip()), encoding="utf-8")
            ref.write_text("null", encoding="utf-8")
            result = subprocess.run(cmd[:6], capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(json.loads(result.stdout)["passed"])


if __name__ == "__main__":
    unittest.main()

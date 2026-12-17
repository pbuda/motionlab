"""Audit world-space motion, Python 3.8+. Example input (UTF-8 JSON):

{"fps":24, "loop":true,
 "markers":{"hip":[[0,0,1],[0.12,0,0.96],[0,0,1]],
            "heel":[[0,0,0.8],[0,0,0.8],[0,0,0.8]]},
 "bones":[["hip","heel",0.2]], "plants":[["heel",0,2]]}

Use metres, XYZ world coordinates, synchronized samples at a constant fps.
Each bone gives two markers and its positive bind length in metres.
Optional plants give a contact marker and two zero-based inclusive sample
indices, without wrapping. Measure maximum 3D pairwise excursion in each
interval. Use a fixed contact point on rigid ground, or first convert all
tracks to a shared moving-platform frame. Optional loop=true means the last
sample must repeat the first in world space. Keep it for checking, omit it
from playback. For travelling root motion use loop=false (the default).
Reference locks compare designated samples pointwise, without alignment.
Add --same-checks with --reference to require identical marker sets, loop
conventions, undirected bone pairs and inclusive plant windows, without
duplicates. Bind lengths stay specific to each clip. Locks remain optional.

python audit_motion.py clip.json --reference base.json --lock heel --lock hip
Thresholds use millimetres. Exit 0 passed, 1 outside limits, 2 invalid input.
All checks are discrete. Surface contacts and artistic quality need review.
"""
import argparse
import json
import math
from itertools import combinations
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def inspect_clip(clip):
    require(isinstance(clip, dict), "Expected a JSON object")
    fps, loop = clip.get("fps"), clip.get("loop", False)
    require(finite(fps) and fps > 0, "fps must be positive and finite")
    require(type(loop) is bool, "loop must be a boolean")
    markers = clip.get("markers")
    require(isinstance(markers, dict) and markers, "Expected named markers")
    count = None
    for name, points in markers.items():
        require(isinstance(name, str) and name.strip(), "Invalid marker name")
        require(isinstance(points, list) and len(points) >= 2 + loop,
                f"{name} needs at least two samples plus any duplicate end")
        if count is None:
            count = len(points)
        require(len(points) == count, f"Sample count mismatch for {name}")
        for i, xyz in enumerate(points):
            require(isinstance(xyz, list) and len(xyz) == 3 and all(map(finite, xyz)),
                    f"Expected finite XYZ at {name}[{i}]")
    return fps, count, loop


def definitions(clip, count):
    tracks = clip["markers"]
    bones, plants = clip.get("bones"), clip.get("plants", [])
    require(isinstance(bones, list) and isinstance(plants, list),
            "Expected bones and optional plants as lists")
    for row in bones:
        require(isinstance(row, list) and len(row) == 3, "Invalid bone row")
        a, b, bind = row
        require(all(isinstance(n, str) and n in tracks for n in (a, b))
                and a != b and finite(bind) and bind > 0, f"Invalid bone {row}")
    for row in plants:
        require(isinstance(row, list) and len(row) == 3, "Invalid plant row")
        name, start, end = row
        require(isinstance(name, str) and name in tracks and type(start) is int
                and type(end) is int and 0 <= start < end < count, f"Invalid plant {row}")
    return bones, plants


def coverage(bones, plants):
    # A distance is symmetric. Reversing endpoints cannot hide a duplicate.
    spans = {tuple(sorted((a, b))) for a, b, _ in bones}
    windows = {tuple(row) for row in plants}
    require(len(spans) == len(bones), "Duplicate bone check")
    require(len(windows) == len(plants), "Duplicate plant window")
    return spans, windows


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key")
    return obj


def audit(clip, reference=None, locks=(), *, bone_mm=1., seam_mm=1.,
          plant_mm=5., lock_mm=.1, same_checks=False):
    fps, count, loop = inspect_clip(clip)
    tracks = clip["markers"]
    limits = dict(bone=bone_mm, seam=seam_mm, plant=plant_mm, lock=lock_mm)
    require(all(finite(v) and v >= 0 for v in limits.values()),
            "Thresholds must be non-negative and finite")
    bones, plants = definitions(clip, count)
    require(bool(locks or same_checks) == (reference is not None),
            "Use --reference with --lock or --same-checks")
    if reference is not None:
        require(inspect_clip(reference) == (fps, count, loop),
                "Reference must have matching fps, sample count and loop convention")
    if same_checks:
        require(set(tracks) == set(reference["markers"]), "Marker set differs from reference")
        spans, windows = coverage(bones, plants)
        ref_spans, ref_windows = coverage(*definitions(reference, count))
        require(spans == ref_spans, "Bone coverage differs from reference")
        require(windows == ref_windows, "Plant coverage differs from reference")
        require(len(set(locks)) == len(locks), "Duplicate lock")
    checks = []

    def record(kind, names, samples, **details):
        # Each item is (error in metres, sample indices). Keep the first tie.
        error, indices = max(samples, key=lambda pair: pair[0])
        mm = 1000 * error
        require(finite(mm), f"Distance overflow in {kind} for {names}")
        limit = limits[kind]
        passed = mm <= limit or math.isclose(mm, limit, rel_tol=1e-12)
        checks.append(dict(kind=kind, markers=names, frames=indices,
                           error_mm=mm, passed=passed, **details))

    for a, b, bind in bones:
        record("bone", [a, b], ((abs(math.dist(p, q) - bind), [i])
               for i, (p, q) in enumerate(zip(tracks[a], tracks[b]))), bind_m=bind)
    for name, start, end in plants:
        points = tracks[name]
        record("plant", [name], ((math.dist(points[i], points[j]), [i, j])
               for i, j in combinations(range(start, end + 1), 2)), window=[start, end])
    if loop:
        for name, points in tracks.items():
            record("seam", [name], [(math.dist(points[0], points[-1]), [0, count - 1])])
    for name in locks:
        require(name in tracks and name in reference["markers"], f"Missing lock {name}")
        pairs = zip(tracks[name], reference["markers"][name])
        record("lock", [name], ((math.dist(p, q), [i]) for i, (p, q) in enumerate(pairs)))
    require(checks, "No checks requested")
    result = dict(passed=all(c["passed"] for c in checks), fps=fps, samples=count,
                loop=loop, limits_mm=limits, checks=checks)
    if same_checks:
        result["same_checks"] = True
    return result


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main():
    parser = Parser(description="Measure world-space marker errors in millimetres.")
    parser.add_argument("clip", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--same-checks", action="store_true",
                        help="Require reference marker, span and contact coverage")
    parser.add_argument("--lock", action="append", default=[], metavar="MARKER")
    for kind, default in (("bone", 1.), ("plant", 5.), ("seam", 1.), ("lock", .1)):
        parser.add_argument(f"--{kind}-mm", type=float, default=default,
                            help=f"Error limit, default {default} mm")
    try:
        args = parser.parse_args()
        def load(path):
            return json.loads(path.read_text(encoding="utf-8-sig"),
                              object_pairs_hook=unique_object if args.same_checks else None)
        clip = load(args.clip)
        ref = load(args.reference) if args.reference else None
        require(args.reference is None or ref is not None, "Expected a reference clip")
        report = audit(clip, ref, args.lock, bone_mm=args.bone_mm, seam_mm=args.seam_mm,
                       plant_mm=args.plant_mm, lock_mm=args.lock_mm, same_checks=args.same_checks)
        print(json.dumps(report, allow_nan=False, indent=2))
        return 0 if report["passed"] else 1
    except (ValueError, OSError, OverflowError) as error:
        print(json.dumps(dict(passed=False, error=str(error))))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

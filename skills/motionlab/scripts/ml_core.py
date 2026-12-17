"""Local file operations. Paths and review data enter here, never CLI arguments."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import struct

from audit_motion import audit, unique_object
from ml_contract import LIMITS, viewer_contract

from pack import assemble, check, geometry, load, tracks
from review import selection

ASSETS = Path(__file__).resolve().parents[1] / "assets"
LIMIT = LIMITS["inlineBytesExclusive"]


def render(info, data, standalone=False, start=None):
    header = json.dumps(info, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()
    payload = struct.pack("<I", len(header)) + header + data
    encoded = base64.b64encode(gzip.compress(payload, compresslevel=6, mtime=0)).decode()
    key = hashlib.sha256(payload).hexdigest()[:16]
    template = (ASSETS/"viewer.html").read_text(encoding="utf-8")
    page = template.replace("__KEY__",key).replace("__DATA__",encoded)
    controller = (ASSETS/"controller.js").read_text(encoding="utf-8")
    page = page.replace("__CONTROLLER__", controller).replace("__CONTRACT__", json.dumps(
        viewer_contract(), separators=(",", ":"), ensure_ascii=True).replace("<","\\u003c"))
    page = page.replace("__START__", json.dumps(start,ensure_ascii=True,allow_nan=False).replace("<","\\u003c"))
    if standalone:
        page = (ASSETS/"page.html").read_text(encoding="utf-8").replace("__VIEWER__",page)
    return page.encode("utf-8")


def write_preview(output, page, standalone):
    check(standalone or len(page)<LIMIT,
          f"Inline preview is {len(page)} bytes. Use --clip, increase --grid-mm or request --standalone.")
    check(output.suffix.lower()==".html","Choose an .html output")
    with output.open("xb") as out:
        out.write(page)


def revise(preview, glb, candidate, state, output, *, reference=None, metadata=None,
           standalone=False, play=False):
    """Keep the original B as A. A correction can only replace motion."""
    old, packed, start, _ = selection(preview, state, glb, reference)
    original, candidate = load(glb), load(candidate)
    grid = old["gridMM"]
    fps = old.get("fps") or old["clips"][0]["frames"]/old["clips"][0]["seconds"]
    root = old["root"]
    check(all(json.loads(json.dumps(original[k]))==old[k] for k in ("rig","mapping","inv")),
          "Original rig differs from preview")
    meta = json.loads(metadata.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object) if metadata else {}
    names = [c["name"] for c in old["clips"]]
    info, data, report = assemble(candidate,original,meta,names,fps,grid,old["rig"][root]["name"])
    check(info["root"]==root and all(a["frames"]==b["frames"]
          for a,b in zip(info["clips"],old["clips"])), "Sampling changed since review")
    geom = geometry(original,grid/1000)[0]
    check(packed.startswith(geom) and data.startswith(geom) and old["colors"]==info["colors"],
          "Preview mesh or material changed. Create a fresh review.")
    if grid:
        check(geometry(original,0)[0]==geometry(candidate,0)[0],
              "Original mesh changed under clustering. Create a fresh review.")
    for a,b in zip(info["clips"],old["clips"]):
        a["loop"]=b["loop"]
        a["label"]=b["label"]
    info.update(reviewVersion=3,fps=fps,gridMM=grid,trackA=True,
                start=dict(frame=start["frame"],view=start["view"],variant="B"))
    # Keep the annotations on the shared surface. The old A is no longer
    # in this pair. All notes now navigate to the baseline (previous B).
    for note in start["notes"]:
        note.update(variant="A",mode="single")
    start.update(variant="B",decision=None,paused=not play)
    page = render(info,data,standalone,start)
    write_preview(output,page,standalone)
    return dict(**report,source=info["sha"],reference=info["reference"],bytes=len(page),
                output=str(output),motion=start["motion"],frame=start["frame"],
                annotations=len(start["notes"]),decision=None)


def replay(preview, state, *, glb=None, reference=None, output=None, standalone=False):
    info, data, start, report = selection(preview, state, glb, reference)
    if output:
        page = render(info, data, standalone, start)
        write_preview(output, page, standalone)
        report.update(bytes=len(page), output=str(output))
    return report


def inspect_model(glb):
    model = load(glb)
    return dict(sha256=model["sha"], joints=[model["rig"][j]["name"] for j in model["mapping"]],
                clips=[dict(name=n,duration_s=tracks(model,n)[1]) for n in model["clips"]])


def preview(glb, output, *, reference=None, metadata=None, clip=None, fps=None, root=None,
            frame=None, camera="full", variant="B", grid_mm=0, standalone=False):
    model = load(glb)
    ref = load(reference) if reference else None
    meta = json.loads(metadata.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object) if metadata else {}
    info, data, report = assemble(model,ref,meta,clip,fps,grid_mm,root)
    check(frame is None or 0<=frame<=info["clips"][0]["frames"], "Frame out of bounds")
    check(variant=="B" or ref, "Variant A requires --reference")
    if camera not in ("full","side","iso","feet"):
        hands = [i for i,n in enumerate(info["rig"]) if n["name"]==camera
                 and any(part in camera.lower() for part in ("hand","wrist"))]
        check(len(hands)==1,"Unknown or ambiguous camera")
        camera = f"joint-{hands[0]}"
    info["reviewVersion"] = 3
    info["fps"] = report["fps"]
    info["gridMM"] = grid_mm
    info["start"] = dict(frame=frame,view=camera,variant=variant)
    page = render(info,data,standalone)
    write_preview(output,page,standalone)
    return dict(**report,sha256=info["sha"],reference=info["reference"],bytes=len(page),
                output=str(output),clips=[c["name"] for c in info["clips"]],
                support={c["name"]:("planned" if c["plants"] is not None else "unknown") for c in info["clips"]},
                limitations="Base colors only, quantized normals, weights and sampled motion. A uses B geometry.")


def audit_markers(clip, *, reference=None, lock=(), same_checks=False, **limits):
    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
    ref = read(reference) if reference else None
    check(reference is None or ref is not None, "Expected a reference clip")
    return audit(read(clip), ref, lock, same_checks=same_checks, **limits)

"""Offline Motion Lab preview compiler. Python 3.10+ and standard library."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

from pack import assemble, check, load, tracks
from review import selection

ASSETS = Path(__file__).resolve().parents[1] / "assets"
LIMIT = 1_000_000


def render(info, data, standalone=False, start=None):
    header = json.dumps(info, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()
    payload = struct.pack("<I", len(header)) + header + data
    encoded = base64.b64encode(gzip.compress(payload, compresslevel=6, mtime=0)).decode()
    key = hashlib.sha256(payload).hexdigest()[:16]
    template = (ASSETS/"viewer.html").read_text(encoding="utf-8")
    page = template.replace("__KEY__",key).replace("__DATA__",encoded)
    page = page.replace("__START__", json.dumps(start,ensure_ascii=True,allow_nan=False).replace("<","\\u003c"))
    if standalone:
        page = (ASSETS/"page.html").read_text(encoding="utf-8").replace("__VIEWER__",page)
    return page.encode("utf-8")


def write_preview(args, page):
    check(args.standalone or len(page)<LIMIT,
          f"Inline preview is {len(page)} bytes. Use --clip, increase --grid-mm or request --standalone.")
    check(args.output.suffix.lower()==".html","Choose an .html output")
    with args.output.open("xb") as out:
        out.write(page)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("inspect", "preview"):
        p = sub.add_parser(command)
        p.add_argument("glb", type=Path)
    p.add_argument("-o","--output",type=Path,required=True)
    p.add_argument("--metadata",type=Path)
    p.add_argument("--reference",type=Path,help="A animation on B mesh and materials")
    p.add_argument("--clip",action="append",help="Repeat for each desired clip")
    p.add_argument("--fps",type=float,help="Sampling rate, defaults to metadata fps or 30")
    p.add_argument("--root",help="Joint to track horizontally")
    p.add_argument("--frame",type=int,help="Start paused on a sample of the first selected clip")
    p.add_argument("--camera",default="full",help="full, side, iso, feet or a hand/wrist joint name")
    p.add_argument("--variant",choices=["A","B"],default="B")
    p.add_argument("--grid-mm",type=float,default=0,help="Optional vertex clustering cell size in mm")
    p.add_argument("--standalone",action="store_true",help="Complete offline HTML, no inline size cap")
    replay = sub.add_parser("replay",help="Validate and reopen a paused chat selection")
    replay.add_argument("preview",type=Path,help="Original local Motion Lab HTML")
    replay.add_argument("--state",type=Path,required=True,help="Selection JSON file or - for stdin")
    replay.add_argument("--glb",type=Path,help="Verify the current GLB hash")
    replay.add_argument("--reference",type=Path,help="Verify the reference GLB hash")
    replay.add_argument("--standalone",action="store_true")
    replay.add_argument("-o","--output",type=Path,help="Omit to validate and report only")
    args = parser.parse_args()
    if args.command=="replay":
        info, data, start, report = selection(args)
        if args.output:
            page = render(info,data,args.standalone,start)
            write_preview(args,page)
            report.update(bytes=len(page),output=str(args.output))
        return report
    model = load(args.glb)
    if args.command=="inspect":
        return dict(sha256=model["sha"],joints=[model["rig"][j]["name"] for j in model["mapping"]],
                    clips=[dict(name=n,duration_s=tracks(model,n)[1]) for n in model["clips"]])
    ref = load(args.reference) if args.reference else None
    meta = json.loads(args.metadata.read_text(encoding="utf-8-sig")) if args.metadata else {}
    info, data, report = assemble(model,ref,meta,args.clip,args.fps,args.grid_mm,args.root)
    check(args.frame is None or 0<=args.frame<=info["clips"][0]["frames"], "Frame out of bounds")
    check(args.variant=="B" or ref, "Variant A requires --reference")
    camera = args.camera
    if camera not in ("full","side","iso","feet"):
        hands = [i for i,n in enumerate(info["rig"]) if n["name"]==camera
                 and any(part in camera.lower() for part in ("hand","wrist"))]
        check(len(hands)==1,"Unknown or ambiguous camera")
        camera = f"joint-{hands[0]}"
    info["reviewVersion"] = 2
    info["gridMM"] = args.grid_mm
    info["start"] = dict(frame=args.frame,view=camera,variant=args.variant)
    page = render(info,data,args.standalone)
    write_preview(args,page)
    return dict(**report,sha256=info["sha"],reference=info["reference"],bytes=len(page),
                output=str(args.output),clips=[c["name"] for c in info["clips"]],
                support={c["name"]:("planned" if c["plants"] is not None else "unknown") for c in info["clips"]},
                limitations="Base colors only, quantized normals, weights and sampled motion. A uses B geometry.")


if __name__=="__main__":
    try:
        print(json.dumps(main()))
    except (OSError,ValueError,TypeError,KeyError,IndexError,struct.error,OverflowError,AttributeError,EOFError,zlib.error) as error:
        print(json.dumps(dict(error=str(error) or "Invalid input")),file=sys.stderr)
        sys.exit(2)

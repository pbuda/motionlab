"""Validate a chat selection against the payload of a local Motion Lab preview."""
import base64
import gzip
import hashlib
import io
import json
import math
import re
import struct

from audit_motion import unique_object
from glb import check
from ml_contract import LIMITS, REVIEW_VERSIONS

MAX_PACKET = 256 * 1024 * 1024


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def read_preview(path):
    # Read only the embedded data. Never copy or run scripts supplied with a selection.
    block = re.search(rb"Uint8Array\.from\(atob\('([A-Za-z0-9+/=]+)'\)", path.read_bytes())
    check(block, "No Motion Lab preview data found")
    compressed = base64.b64decode(block[1], validate=True)
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        raw = stream.read(MAX_PACKET + 1)
    check(len(raw) <= MAX_PACKET, "Preview data too large to replay")
    size, = struct.unpack_from("<I",raw)
    info = json.loads(raw[4:4+size])
    return info, raw[4+size:], hashlib.sha256(raw).hexdigest()[:16]


def dominant_joint(data, mapping, tri, bary):
    """Recompute the marker label from the preview's planar skin attributes."""
    nv, _, factor = struct.unpack_from("<IIf", data)
    joints = 12 + nv * (10 if factor else 16)
    pos = joints + 8 * nv
    vertex = 0
    weights = [0.0] * len(mapping)
    for i in range(3 * tri + 3):
        delta = 0
        for shift in range(0, 35, 7):
            part = data[pos]
            pos += 1
            delta |= (part & 127) << shift
            if not part & 128:
                break
        else:
            raise ValueError("Invalid vertex index")
        vertex += (delta >> 1) ^ -(delta & 1)
        if i < 3 * tri:
            continue
        check(0 <= vertex < nv, "Invalid marker vertex")
        for k in range(4):
            index = joints + k * nv + vertex
            j = data[index]
            # Match the viewer's Float32Array rounding, including weight ties.
            value = weights[j] + bary[i % 3] * data[index + 4 * nv]
            weights[j], = struct.unpack("<f", struct.pack("<f", value))
    return mapping[weights.index(max(weights))]


def selection(preview, state, glb=None, reference=None):
    if isinstance(state,dict):
        raw = json.dumps(state, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode()
    else:
        with state.open("rb") as stream:
            raw = stream.read(LIMITS["reviewBytes"]+1)
    check(len(raw) <= LIMITS["reviewBytes"], "Selection exceeds 16 KiB")
    packet = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
    check(isinstance(packet,dict), "Missing frame data")
    state = packet.get("modelContent", packet.get("state", packet))
    check(isinstance(state,dict), "Missing frame data")
    info, data, key = read_preview(preview)
    check(state.get("preview")==key, "Selection belongs to another preview")
    check(info.get("reviewVersion") in REVIEW_VERSIONS and state.get("version") in REVIEW_VERSIONS
          and state["version"]>=info["reviewVersion"],
          "Unconfirmed legacy selection. Pause in an updated viewer.")
    check(state.get("paused") is True, "Playback is moving. Pause or use Discuss frame.")
    check(state.get("source")==info["sha"] and state.get("reference")==info["reference"],
          "Source hashes do not match preview")
    for path, digest in [(glb,info["sha"]), (reference,info["reference"])]:
        if path:
            check(hashlib.sha256(path.read_bytes()).hexdigest()==digest,
                  "Input GLB has changed since this preview")
    start, camera, planned = validate_view(info, data, state)
    notes = state.get("notes",[])
    check(isinstance(notes,list) and len(notes)<=LIMITS["notes"], "Maximum 8 annotations")
    start["notes"] = []
    for note in notes:
        check(isinstance(note,dict) and note.get("pin"), "Annotation needs a surface point")
        text = note.get("text")
        check(isinstance(text,str) and text.strip() and len(text.encode("utf-16-le"))<=2*LIMITS["noteUtf16Units"],
              "Annotation needs 1 to 240 characters")
        item, _, _ = validate_view(info, data, note)
        item.pop("paused")
        start["notes"].append(dict(**item,text=text))
    decision = state.get("decision")
    check(decision is None or (info["reference"] and decision in ("accept","revise")),
          "Invalid decision for variant B")
    start["decision"] = decision
    report = dict(preview=key,source=info["sha"],reference=info["reference"],camera=camera,
                  verifiedCurrent=bool(glb),verifiedReference=bool(reference),
                  plannedSupport=planned,gridMM=info["gridMM"],**start)
    return info, data, start, report


def validate_view(info, data, state):
    clip = next((c for c in info["clips"] if c["name"]==state.get("motion")),None)
    check(clip, "Unknown motion")
    f = state.get("frame")
    check(type(f) is int and 0<=f<=clip["frames"] and state.get("frames")==clip["frames"],
          "Frame out of bounds or different sample rate")
    seconds = clip["seconds"]*f/clip["frames"]
    check(number(state.get("seconds")) and abs(seconds-state["seconds"])<1e-6,
          "Frame and timestamp disagree")
    variant = state.get("variant")
    check(variant=="B" or (variant=="A" and info["reference"]), "Unknown variant")
    mode = state.get("mode","single")
    check(mode=="single" or (info["reference"] and
          (mode=="split" or (variant=="B" and mode in ("overlay","changes")))),
          "Invalid comparison mode")
    cameras = {"full":"Full body","feet":"Footwork","side":"Side","iso":"Isometric"}
    for i,n in enumerate(info["rig"]):
        if re.search("hand|wrist",n["name"],re.I):
            cameras[f"joint-{i}"] = n["name"]
    view = state.get("view")
    check(view in cameras, "Unknown camera")
    check(all(number(state.get(k)) for k in ("turn","tilt","zoom"))
          and .04<=state["tilt"]<=1.48 and .52<=state["zoom"]<=4, "Invalid orbit or zoom")
    offset = state.get("offset")
    check(isinstance(offset,list) and len(offset)==2 and all(number(x) and abs(x)<=1 for x in offset),
          "Invalid grid offset")
    viewport = state.get("viewport")
    check(isinstance(viewport,list) and len(viewport)==2
          and all(type(x) is int and 0<x<=32768 for x in viewport), "Invalid viewport")
    hit = state.get("pin")
    if hit is not None:
        check(isinstance(hit,dict), "Invalid surface point")
        _,ni = struct.unpack_from("<II",data)
        tri,bary,joint = hit.get("triangle"),hit.get("bary"),hit.get("jointIndex")
        check(type(tri) is int and 0<=tri<ni//3 and isinstance(bary,list) and len(bary)==3
              and all(number(x) and 0<=x<=1 for x in bary) and abs(sum(bary)-1)<1e-5,
              "Invalid surface point")
        check(type(joint) is int and joint==dominant_joint(data,info["mapping"],tri,bary) and
              hit.get("joint")==info["rig"][joint]["name"], "Unknown joint")
        hit = dict(triangle=tri,bary=bary,jointIndex=joint,joint=info["rig"][joint]["name"])
    planned = None
    if variant=="B" and clip["plants"] is not None:
        planned = [side for side,start,end in clip["plants"] if start<=f<=end]
    # Use only validated values from model-visible data.
    start = dict(motion=clip["name"],frame=f,frames=clip["frames"],seconds=seconds,view=view,variant=variant,
                 turn=state["turn"],tilt=state["tilt"],zoom=state["zoom"],offset=offset,
                 quarter=state.get("quarter") is True,paused=True,viewport=viewport,pin=hit)
    start["mode"] = mode
    return start, cameras[view], planned

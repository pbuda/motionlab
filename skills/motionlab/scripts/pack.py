"""Portable motion preview data. No scene import, external resources or application runtime."""
import hashlib
import math
import struct
from pathlib import Path
from glb import check, parse_glb, sample, norm

IDENTITY = [1 if i % 5 == 0 else 0 for i in range(16)]
DEFAULT = {"translation": [0, 0, 0], "rotation": [0, 0, 0, 1], "scale": [1, 1, 1]}


def load(path):
    raw = Path(path).read_bytes()
    doc, read = parse_glb(raw)
    check(not doc.get("extensionsRequired"), "Required GLB extensions are unsupported")
    check(len(doc.get("skins", [])) == 1, "Expected one shared skin")
    nodes = doc["nodes"]
    skin = doc["skins"][0]
    joints = skin["joints"]
    check(0 < len(joints) <= 200 and len(set(joints)) == len(joints), "Expected 1–200 unique joints")
    parents = {}
    for i, n in enumerate(nodes):
        for j in n.get("children", []):
            check(0 <= j < len(nodes) and j not in parents, "Invalid hierarchy")
            parents[j] = i
    order = []
    for joint in joints:
        chain = []
        while joint not in order:
            check(0 <= joint < len(nodes) and joint not in chain, "Invalid or cyclic joint hierarchy")
            chain.append(joint)
            if joint not in parents:
                break
            joint = parents[joint]
        order.extend(reversed(chain))
    rig = []
    for i in order:
        node = nodes[i]
        check("matrix" not in node, "Export TRS transforms for all joint ancestors")
        rig.append(dict(name=node.get("name", f"node-{i}"),
                        parent=order.index(parents[i]) if i in parents else -1,
                        **{k: node.get(k, v) for k, v in DEFAULT.items()}))
    inv = list(read(skin["inverseBindMatrices"])) if "inverseBindMatrices" in skin else [IDENTITY]*len(joints)
    check(len(inv) == len(joints) and all(len(m)==16 for m in inv), "Invalid inverse bind matrices")
    mapping = [order.index(j) for j in joints]
    clips = {}
    for idx, a in enumerate(doc.get("animations", [])):
        name = a.get("name") or f"Clip {idx+1}"
        check(name not in clips, "Duplicate clip name")
        clips[name] = a
    check(clips, "No animation clips")
    return dict(doc=doc, read=read, sha=hashlib.sha256(raw).hexdigest(),
                order=order, rig=rig, inv=inv, mapping=mapping, clips=clips)


def tracks(model, name):
    anim = model["clips"][name]
    read, order = model["read"], model["order"]
    result = {}
    for ch in anim["channels"]:
        node, key = ch["target"]["node"], ch["target"]["path"]
        check(key in DEFAULT, f"Unsupported animation path {key}")
        if node not in order:
            continue
        sampler = anim["samplers"][ch["sampler"]]
        times = [v for v, in read(sampler["input"])]
        values = list(read(sampler["output"]))
        kind = sampler.get("interpolation", "LINEAR")
        check(kind in ("STEP", "LINEAR", "CUBICSPLINE"), "Unsupported interpolation")
        check(math.isfinite(times[-1]) and times[0] >= 0 and all(a < b for a,b in zip(times,times[1:])), "Invalid key times")
        check(len(times)*(3 if kind == "CUBICSPLINE" else 1)==len(values)
              and all(len(v)==len(DEFAULT[key]) for v in values), "Invalid channel shape")
        ident = (order.index(node), key)
        check(ident not in result, "Duplicate animation channel")
        result[ident] = (times, values, kind, key=="rotation")
    check(result, f"No joint motion in {name}")
    return result, max(track[0][-1] for track in result.values())


def encode_motion(channels, frames, duration, stream):
    entries = []
    for (node,key), track in channels.items():
        values = []
        for f in range(frames+1):
            t = duration*f/frames
            # Match sample boundaries stored as float32 in the GLB.
            v = sample(track, struct.unpack("<f",struct.pack("<f",t))[0])
            values.append(norm(v) if key=="rotation" else v)
        axes = []
        for series in zip(*values):
            lo, hi = min(series), max(series)
            step = (hi-lo)/65535
            if step < 1e-11:
                axes.append([lo,0])
                continue
            axes.append([lo,step])
            prev = slope = 0
            for value in series:
                q = round((value-lo)/step)
                stream.extend(struct.pack("<H",(q-prev-slope) & 65535))
                slope,prev = q-prev,q
        entries.append([node,key,axes])
    return entries


def palette(doc):
    colors = []
    for m in doc.get("materials", []) + [{}]:
        p = m.get("pbrMetallicRoughness", {})
        colors.append([round(c**(1/2.2)*255) for c in p.get("baseColorFactor",[1]*4)[:3]]
                      + [round(p.get("metallicFactor",1)*255)])
    check(len(colors)<=256, "Maximum 255 materials")
    return colors


def geometry(model, grid):
    doc, read = model["doc"], model["read"]
    vertices, indices = bytearray(), bytearray()
    last = source = count = 0
    bounds = [[math.inf]*3, [-math.inf]*3]
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        check(node.get("skin")==0, "All meshes must use the shared skin")
        for p in doc["meshes"][node["mesh"]]["primitives"]:
            check(p.get("mode",4)==4 and "targets" not in p, "Only triangles without morph targets")
            mat = p.get("material",len(doc.get("materials",[])))
            check(0 <= mat <= len(doc.get("materials",[])), "Invalid material")
            a = p["attributes"]
            fields = ("POSITION","NORMAL","JOINTS_0","WEIGHTS_0")
            check(all(k in a for k in fields) and "WEIGHTS_1" not in a, "Require normals and up to four skin influences")
            lookup, mapping = {}, []
            for pos, normal, joints, weights in zip(*(read(a[k]) for k in fields), strict=True):
                check(len(pos)==len(normal)==3 and len(joints)==len(weights)==4, "Invalid vertex attributes")
                check(all(0 <= j < len(model["mapping"]) for j in joints), "Invalid joint index")
                check(min(weights)>=0 and sum(weights)>0, "Invalid skin weights")
                major = weights.index(max(weights))
                if grid:
                    cell = (*[round(v/grid) for v in pos], joints[major])
                    if cell in lookup:
                        mapping.append(lookup[cell])
                        continue
                    lookup[cell] = len(vertices)//24
                mapping.append(len(vertices)//24)
                weight = [round(w*255/sum(weights)) for w in weights]
                weight[major] += 255-sum(weight)
                vertices.extend(struct.pack("<3f3bB8B", *pos, *(round(n*127) for n in normal),mat,*joints,*weight))
                for i,v in enumerate(pos):
                    bounds[0][i] = min(bounds[0][i],v)
                    bounds[1][i] = max(bounds[1][i],v)
            ids = (row[0] for row in read(p["indices"])) if "indices" in p else iter(range(len(mapping)))
            for tri in zip(ids,ids,ids,strict=True):
                source += 1
                face = [mapping[i] for i in tri]
                if len(set(face))<3:
                    continue
                count += 1
                for index in face:
                    delta = index-last
                    last = index
                    v = 2*abs(delta)-(delta<0)
                    while v>=128:
                        indices.append(128+(v&127))
                        v >>= 7
                    indices.append(v)
    check(count>0, "No triangles left, reduce --grid-mm")
    nv = len(vertices)//24
    # Keep full float positions without clustering. For compact previews store
    # bounded per-axis position deltas and group attribute bytes for gzip.
    factor = min(4096, 32766 / max(.001, *(abs(x) for v in bounds for x in v))) if grid else 0
    packed = bytearray(struct.pack("<IIf",nv,count*3,factor))
    if factor:
        for axis in range(3):
            last = 0
            for offset in range(axis*4,len(vertices),24):
                x, = struct.unpack_from("<f",vertices,offset)
                q = round(x*factor)
                packed.extend(struct.pack("<H",(q-last)&65535))
                last = q
    else:
        for k in range(12):
            packed.extend(vertices[k::24])
    for k in range(12,24):
        packed.extend(vertices[k::24])
    return packed+indices, bounds, source, count


def compatible(b,a):
    check(b["rig"]==a["rig"] and b["mapping"]==a["mapping"] and b["inv"]==a["inv"],
          "Incompatible rig, bind pose or joint order for animation comparison")


def assemble(model, reference, meta, names, fps, grid, root):
    if reference:
        compatible(model,reference)
    if meta.get("glb_sha256"):
        check(meta["glb_sha256"]==model["sha"], "Metadata GLB hash mismatch")
    if fps is None:
        fps = meta.get("fps",30)
    check(type(fps) in (float,int) and 0<fps<=480, "Invalid frame rate")
    check(math.isfinite(grid) and grid>=0, "Invalid grid size")
    side = {c["name"]:c for c in meta.get("clips",[])}
    check(len(side)==len(meta.get("clips",[])) and set(side)<=set(model["clips"]), "Unknown or duplicate metadata clip")
    rig = model["rig"]
    if root:
        roots = [i for i,n in enumerate(rig) if n["name"]==root]
    else:
        roots = [j for j in model["mapping"] if rig[j]["parent"] not in model["mapping"]]
    check(len(roots)==1, "Unknown or ambiguous tracking joint. Select one with --root NAME.")
    clips, stream = [], bytearray()
    check(not names or len(set(names))==len(names), "Repeated --clip")
    for name in names or model["clips"]:
        check(name in model["clips"], f"Unknown clip {name}")
        cfg = side.get(name,{})
        channels, duration = tracks(model,name)
        frames = round(fps*duration)
        check(0<frames<=100000, "Clip length outside sampling range")
        check(cfg.get("frames",frames)==frames and meta.get("fps",fps)==fps, "Metadata frame rate or duration mismatch")
        check(type(cfg.get("loop",False)) is bool, "Invalid loop flag")
        plants = cfg.get("plants")
        if plants is not None:
            check(isinstance(plants,list), "Expected support windows as a list")
            for s,i,j in plants:
                check(s in ("L","R") and type(i)==type(j)==int and 0<=i<=j<=frames,"Invalid support window")
        entry = dict(name=name,label=cfg.get("label",name),frames=frames,seconds=duration,
                     loop=cfg.get("loop",False),plants=plants,
                     current=encode_motion(channels,frames,duration,stream))
        if reference:
            check(name in reference["clips"], f"Missing reference clip {name}")
            prev, length = tracks(reference,name)
            check(abs(duration-length)<1e-5,"Reference duration mismatch")
            shared = [k for k in prev if prev[k]==channels.get(k)]
            entry["reuse"] = [index for index,k in enumerate(channels) if k in shared]
            entry["reference"] = encode_motion({k:v for k,v in prev.items() if k not in shared},frames,length,stream)
        clips.append(entry)
    geom, bounds, source, count = geometry(model,grid/1000)
    info = dict(clips=clips,rig=rig,inv=model["inv"],mapping=model["mapping"],root=roots[0],
                colors=palette(model["doc"]),bounds=bounds,sha=model["sha"],
                reference=reference["sha"] if reference else None)
    return info,geom+stream,dict(triangles=count,original_triangles=source,grid_mm=grid,fps=fps)

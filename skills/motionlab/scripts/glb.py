"""Read GLB 2.0 accessors and sample local TRS channels."""
import json, struct
from bisect import bisect_right
from math import acos, sin, sqrt

N = {"SCALAR":1, "VEC2":2, "VEC3":3, "VEC4":4, "MAT4":16}
FORMAT = {5120:"b", 5121:"B", 5122:"h", 5123:"H", 5125:"I", 5126:"f"}
DIV = {5120:127, 5121:255, 5122:32767, 5123:65535}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def parse_glb(raw):
    magic, version, total = struct.unpack_from("<4sII", raw)
    check(magic == b"glTF" and version == 2 and total == len(raw), "Invalid GLB header")
    chunks = {}
    pos = 12
    while pos < total:
        size, tag = struct.unpack_from("<I4s", raw, pos)
        pos += 8
        check(pos + size <= total and size % 4 == 0, "Invalid GLB chunk length")
        check(tag not in chunks, "Duplicate GLB chunk")
        chunks[tag] = memoryview(raw)[pos:pos+size]
        pos += size
    doc = json.loads(bytes(chunks[b"JSON"]))
    buf = chunks[b"BIN\x00"]
    check(doc["asset"]["version"] == "2.0", "Expected glTF 2.0")
    check(len(doc["buffers"]) == 1 and len(buf) >= doc["buffers"][0]["byteLength"], "Missing GLB binary data")
    check("uri" not in doc["buffers"][0], "External buffers are not supported")
    buf = buf[:doc["buffers"][0]["byteLength"]]

    def read(index):
        check(0 <= index < len(doc["accessors"]), "Invalid accessor index")
        a = doc["accessors"][index]
        kind, count = a["componentType"], a["count"]
        check("sparse" not in a, f"Unsupported sparse accessor {index}")
        check(0 <= a["bufferView"] < len(doc["bufferViews"]), "Invalid buffer view index")
        view = doc["bufferViews"][a["bufferView"]]
        check(view.get("buffer", 0) == 0 and view.get("byteOffset", 0) >= 0 and view.get("byteOffset", 0) + view["byteLength"] <= len(buf), "Invalid GLB buffer view")
        reader = struct.Struct("<"+FORMAT[kind]*N[a["type"]])
        stride = view.get("byteStride", reader.size)
        base = a.get("byteOffset", 0)
        check(base >= 0 and count > 0 and stride >= reader.size and base + (count-1)*stride + reader.size <= view["byteLength"],
              f"Accessor {index} exceeds its buffer view")
        start = base + view.get("byteOffset", 0)
        if stride == reader.size:
            values = reader.iter_unpack(buf[start:start+stride*count])
        else:
            values = (reader.unpack_from(buf, start + i*stride) for i in range(count))
        if a.get("normalized"):
            d = DIV[kind]
            return (tuple(max(-1., v/d) for v in row) for row in values)
        return values
    return doc, read


def norm(q):
    n = sqrt(sum(a*a for a in q))
    check(n > 1e-12, "Invalid zero quaternion")
    return tuple(a/n for a in q)


def sample(track, t):
    ts, values, mode, rotation = track
    i = max(0, bisect_right(ts, t)-1)
    if i == len(ts)-1 or t <= ts[i] or mode == "STEP":
        return values[3*i+1 if mode == "CUBICSPLINE" else i]
    dt = ts[i+1]-ts[i]
    u = (t-ts[i])/dt
    if mode == "CUBICSPLINE":
        a, tangent_a, tangent_b, b = values[3*i+1:3*i+5]
        return tuple((1-u)**2*((1+2*u)*x+u*dt*p) + u*u*((3-2*u)*y+(u-1)*dt*q)
                     for x,p,q,y in zip(a,tangent_a,tangent_b,b))
    a,b = values[i:i+2]
    s,r = 1-u,u
    if rotation:
        d = sum(x*y for x,y in zip(a,b))
        if d < 0:
            b = tuple(-y for y in b)
            d = -d
        if d < .999999:
            angle = acos(d)
            s,r = sin(s*angle)/sin(angle),sin(r*angle)/sin(angle)
    return tuple(s*x+r*y for x,y in zip(a,b))

"""One operation registry for the Python API, CLI, embedded viewer and documentation."""
from copy import deepcopy

VERSION = "0.4.0"
API_VERSION = 1
REVIEW_VERSIONS = (2, 3)
LIMITS = dict(inlineBytesExclusive=1_000_000, requestBytes=1_048_576, reviewBytes=16_384,
              notes=8, noteUtf16Units=240, annotatedSnapshotBytes=14_000, bridgeBytes=15_000)
DRAFT = "https://json-schema.org/draft/2020-12/schema"


def obj(properties, required=None, *, extra=False):
    return dict(type="object", properties=properties,
                required=list(properties if required is None else required), additionalProperties=extra)


def text(**kw):
    return dict(type="string", minLength=1, **kw)


def array(items, **kw):
    return dict(type="array", items=items, **kw)


def choice(*values):
    return dict(type="string", enum=list(values))


def path(description):
    return text(format="path", description=description)


def flag(description):
    return dict(type="boolean", default=False, description=description)


def operation(summary, properties, required, example, cli=None, positional=None):
    entry = dict(runtime="local" if cli else "viewer", summary=summary,
                 params=obj(properties, required), example=example)
    if cli:
        entry.update(cli=cli, positional=positional)
    return entry


GLB = path("Current B export")
REF = path("Reference A export on the same rig")
PLAN = path("Optional support plan for B")
OUTPUT = path("New HTML path. Existing files are protected.")
STANDALONE = flag("Complete offline HTML without the inline size cap")
FRAME = dict(type="integer", minimum=0, description="Frame index, starting at zero")
VARIANT = choice("A","B")
MODE = choice("single","split","overlay","changes")
BOOLEAN = dict(type="boolean")
NUMBER = dict(type="number")
INTEGER = dict(type="integer")
HASH = text(pattern="^[a-f0-9]{64}$")
CONTROL = dict(
    motion=text(), frame=FRAME, view=text(description="Preset or joint-N camera ID"),
    variant=VARIANT, mode=MODE, paused=BOOLEAN, quarter=BOOLEAN,
    turn=NUMBER, tilt=dict(type="number",minimum=.04,maximum=1.48),
    zoom=dict(type="number",minimum=.52,maximum=4))
REVIEW = dict(preview=path("Original HTML preview"),
              state={"type":["string","object"],"minLength":1,
                     "description":"Review JSON path or an inline selection object"},
              glb=GLB, reference=REF, standalone=STANDALONE, output=OUTPUT)
AUDIT = {name+"_mm":dict(type="number", minimum=0, default=limit, description="Limit in millimetres")
         for name,limit in (("bone",1),("plant",5),("seam",1),("lock",.1))}
METHODS = {
    "model.inspect": operation("Read the source hash, joints and clips.",
        dict(glb=GLB), ["glb"], dict(glb="current.glb"), "inspect", "glb"),
    "preview.create": operation("Build a self-contained GLB animation preview.",
        dict(glb=GLB, output=OUTPUT, reference=REF, metadata=PLAN,
             clip=array(text(), minItems=1, uniqueItems=True, description="Clip names in playback order"),
             fps=dict(type="number",exclusiveMinimum=0,maximum=480,description="Sampling rate in Hz"),
             root=text(description="Tracking joint name"), frame=FRAME,
             camera=text(default="full",description="full, side, iso, feet or hand/wrist joint name"),
             variant=dict(VARIANT,default="B"), grid_mm=dict(type="number",minimum=0,default=0,
                 description="Vertex clustering in mm. Zero keeps all vertices."),
             standalone=STANDALONE),
        ["glb","output"],dict(glb="current.glb",output="view.html",reference="reference.glb",
                               metadata="plan.json",frame=15,camera="feet"),"preview","glb"),
    "review.replay": operation("Validate a paused review, optionally write the restored view.",
        REVIEW, ["preview","state"], dict(preview="view.html",state="selection.json",
        glb="current.glb",reference="reference.glb"),"replay","preview"),
    "review.revise": operation("Compare a corrected export with the reviewed B.",
        dict(REVIEW,candidate=path("Candidate GLB with the same preview mesh and rig"),
             metadata=PLAN,play=flag("Play from the saved frame")),
        ["preview","state","glb","candidate","output"],
        dict(preview="view.html",state="selection.json",glb="current.glb",
             candidate="correction.glb",output="revision.html"),"revise","preview"),
    "markers.audit": operation("Measure world-space marker errors in millimetres.",
        dict(clip=path("World marker JSON"), reference=path("Baseline marker JSON"),
             same_checks=flag("Require matching reference coverage"),
             lock=array(text(),description="Marker names to compare"), **AUDIT),
        ["clip"],dict(clip="markers.json",plant_mm=5),"audit","clip"),
    "session.get": operation("Read a detached snapshot without pausing.",{},[],{}),
    "session.show": operation("Open a pose, resetting unspecified camera and playback settings.",
        CONTROL,["motion"],dict(motion="Walk",frame=15,view="feet",paused=True)),
    "motion.select": operation("Start a clip at frame zero.",dict(motion=text()),["motion"],dict(motion="Salute")),
    "motion.seekFrame": operation("Seek to a sample and pause.",dict(frame=FRAME),["frame"],dict(frame=15)),
    "motion.play": operation("Play at normal or quarter speed.",dict(quarter=BOOLEAN),[],dict(quarter=True)),
    "motion.pause": operation("Pause on the current sample.",{},[],{}),
    "camera.preset": operation("Select a camera and reset orbit and zoom.",
        dict(view=CONTROL["view"]),["view"],dict(view="iso")),
    "camera.orbit": operation("Set absolute orbit angles in radians and zoom.",
        {k:CONTROL[k] for k in ("turn","tilt","zoom")},["turn","tilt","zoom"],dict(turn=-.85,tilt=.21,zoom=1.3)),
    "compare.mode": operation("Set the comparison mode and optional variant.",
        dict(mode=MODE,variant=VARIANT),["mode"],dict(mode="split")),
    "selection.markJoint": operation("Mark a representative triangle influenced by a joint and pause.",
        dict(joint=text()),["joint"],dict(joint="arm.R")),
    "annotations.add": operation("Save a note on the marked surface point.",
        dict(text=text(maxLength=LIMITS["noteUtf16Units"])),["text"],dict(text="Check the elbow.")),
    "review.decide": operation("Record a decision on B or clear it.",
        dict(decision=choice("accept","revise","clear")),["decision"],dict(decision="revise")),
}


def capabilities():
    return dict(version=VERSION,apiVersion=API_VERSION,reviewVersions=list(REVIEW_VERSIONS),
                methods=deepcopy(METHODS), limits=LIMITS.copy())


def viewer_contract():
    return dict(version=VERSION, apiVersion=API_VERSION, limits=LIMITS.copy(),
                local=[name for name,spec in METHODS.items() if spec["runtime"]=="local"],
                methods={name:spec["params"] for name,spec in METHODS.items() if spec["runtime"]=="viewer"})

def review_schema():
    """Normalized model-visible review. Runtime also checks the actual preview."""
    def vector(size, lo=None, hi=None):
        items = NUMBER if lo is None else dict(type="number",minimum=lo,maximum=hi)
        return array(items,minItems=size,maxItems=size)

    pin = obj(dict(triangle=FRAME,bary=vector(3,0,1),jointIndex=FRAME,joint=text()))
    pose = dict(CONTROL,seconds=dict(type="number",minimum=0),
                frames=dict(type="integer",minimum=1), offset=vector(2,-1,1),
                viewport=array(dict(type="integer",minimum=1,maximum=32768),minItems=2,maxItems=2))
    note = dict(pose,pin=pin,text=text(maxLength=LIMITS["noteUtf16Units"]))
    del note["paused"]
    fields = dict(pose,version={"enum":list(REVIEW_VERSIONS)},preview=text(pattern="^[0-9a-f]{16}$"),
                  source=HASH,reference={"anyOf":[HASH,{"type":"null"}]},
                  revision=INTEGER, camera=text(), pin={"anyOf":[pin,{"type":"null"}]},
                  plannedSupport={"anyOf":[array(choice("L","R")),{"type":"null"}]},
                  notes=array(obj(note),maxItems=LIMITS["notes"]), decision={"enum":["accept","revise",None]})
    optional = {"notes","decision","pin","quarter","revision","camera","mode","plannedSupport"}
    return obj(fields,[k for k in fields if k not in optional],extra=True)


def results():
    """Public result fields. Additional measurements may appear in minor releases."""
    def record(**fields):
        return obj(fields,extra=True)
    artifact = dict(output=text(),bytes=INTEGER,triangles=INTEGER,original_triangles=INTEGER,
                    grid_mm=NUMBER,fps=NUMBER)
    review = review_schema()
    local = {
        "model.inspect": record(sha256=HASH,joints=array(text()),
                                clips=array(record(name=text(),duration_s=NUMBER))),
        "preview.create": record(**artifact,sha256=HASH,clips=array(text()),support={"type":"object"},
                                 reference=review["properties"]["reference"],limitations=text()),
        "review.replay": record(source=HASH,preview=text(),motion=text(),frame=FRAME,
                                notes=review["properties"]["notes"],decision=review["properties"]["decision"],
                                paused={"const":True},verifiedCurrent=BOOLEAN,verifiedReference=BOOLEAN),
        "review.revise": record(**artifact,source=HASH,reference=HASH,annotations=INTEGER,
                                motion=text(),frame=FRAME,decision={"type":"null"}),
        "markers.audit": record(passed=BOOLEAN,samples=INTEGER,fps=NUMBER,loop=BOOLEAN,
                                limits_mm={"type":"object"},checks=array(record(kind=text(),passed=BOOLEAN,
                                error_mm=NUMBER,frames=array(INTEGER),markers=array(text())))),
    }
    return local


def schema(name):
    if name=="review":
        body = review_schema()
    elif name=="request":
        body = {"oneOf":[obj(dict(apiVersion={"const":API_VERSION},method={"const":key},
                                 params=entry["params"])) for key,entry in METHODS.items()]}
    elif name=="response":
        local = results()
        variants = [obj(dict(apiVersion={"const":API_VERSION},ok={"const":True},
                             method={"const":key},result=value)) for key,value in local.items()]
        variants.append(obj(dict(apiVersion={"const":API_VERSION},ok={"const":True},
                            method=choice(*viewer_contract()["methods"]),result=review_schema())))
        variants.append(obj(dict(apiVersion={"const":API_VERSION},ok={"const":False},
                            error=obj(dict(code=text(),message=text())))))
        body = {"oneOf":variants}
    else:
        raise ValueError("Unknown schema")
    return deepcopy({"$schema":DRAFT,"title":"Motion Lab "+name,**body})

"""Original procedural mannequin. Generate a motion pair, a revision and a support plan."""
import argparse
import hashlib
import json
import struct
from math import acos, atan2, cos, sin, pi
from pathlib import Path


def build(reference=False, correction=False):
    data = bytearray()
    nodes, primitives, accessors, views, animations = [], [], [], [], []
    palette = [(0.8,0.87,0.9),(.055,.105,.17),(.97,.32,.05),(.01,.025,.05),(.04,.77,.94)]
    colors = [dict(pbrMetallicRoughness=dict(baseColorFactor=[*c,1],metallicFactor=.22))
              for c in palette]

    def array(rows, kind, fmt='f', bounds=False):
        data.extend(bytes(-len(data)%4))
        start = len(data)
        for row in rows:
            data.extend(struct.pack('<'+fmt*len(row),*row))
        view = dict(buffer=0,byteOffset=start,byteLength=len(data)-start)
        a = dict(bufferView=len(views),type=kind,count=len(rows),componentType=5126 if fmt=='f' else 5123)
        if bounds:
            a.update(min=list(map(min,zip(*rows))),max=list(map(max,zip(*rows))))
        accessors.append(a)
        views.append(view)
        return len(accessors)-1

    origins = []
    def joint(name,parent,x,y,z):
        n = dict(name=name,translation=[x,y,z])
        base = (0,0,0)
        if parent is not None:
            nodes[parent].setdefault("children",[]).append(len(nodes))
            base = origins[parent]
        nodes.append(n)
        origins.append(tuple(a+b for a,b in zip(base,n["translation"])))
        return len(nodes)-1

    def oval(j, color, center, radii, exponent=1):
        # Rounded shells with analytic normals. Each part belongs to its pivot.
        verts,normals,faces = [],[],[]
        def power(x,n):
            return (-1 if x<0 else 1)*abs(x)**n
        for r in range(13):
            lat = (r/12-.5)*pi
            for k in range(20):
                lon = k*pi/10
                def direction(n):
                    return power(cos(lat)*cos(lon),n),power(sin(lat),n),power(cos(lat)*sin(lon),n)
                verts.append([x+y+z*v for x,y,z,v in zip(origins[j],center,radii,direction(exponent))])
                normal = [v/z for z,v in zip(radii,direction(2-exponent))]
                length = sum(x*x for x in normal)**.5
                normals.append([v/length for v in normal])
                if r:
                    a,b = r*20+k,r*20+(k+1)%20
                    faces.extend([(a-20,),(a,),(b,),(a-20,),(b,),(b-20,)])
        attrs = dict(POSITION=array(verts,"VEC3",bounds=True),NORMAL=array(normals,"VEC3"),
                     JOINTS_0=array([(j,0,0,0)]*len(verts),"VEC4","H"),
                     WEIGHTS_0=array([(1,0,0,0)]*len(verts),"VEC4"))
        primitives.append(dict(attributes=attrs,indices=array(faces,"SCALAR","H"),material=color))

    root = joint("root",None,0,0,0)
    hips = joint("hips",root,0,.92,0)
    chest = joint("chest",hips,0,.29,0)
    head = joint("head",chest,0,.32,0)
    oval(hips,1,(0,.02,0),(.19,.13,.115),.72)
    oval(hips,3,(0,.155,0),(.135,.145,.116),.7)
    oval(chest,0,(0,.035,0),(.222,.17,.138),.78)
    oval(chest,2,(0,.05,-.135),(.085,.028,.012),.45)
    oval(chest,1,(0,.223,0),(.084,.1,.078))
    oval(head,0,(0,0,0),(.14,.155,.14),.75)
    oval(head,3,(0,.005,-.083),(.139,.086,.084),.53)
    for sign, side in ((1,"L"),(-1,"R")):
        oval(head,4,(sign*.05,.01,-.166),(.022,.035,.01),.68)
        leg = joint("upper_leg."+side,hips,.113*sign,0,0)
        knee = joint("knee."+side,leg,0,-.44,0)
        ankle = joint("foot."+side,knee,0,-.44,0)
        arm = joint("arm."+side,chest,.27*sign,.122,0)
        elbow = joint("elbow."+side,arm,0,-.31,0)
        hand = joint("hand."+side,elbow,0,-.27,0)
        oval(leg,0,(0,-.219,0),(.095,.20,.097),.81)
        oval(knee,1,(0,0,0),(.077,.078,.078))
        oval(knee,2,(0,-.036,-.074),(.062,.066,.023),.72)
        oval(knee,0,(0,-.222,0),(.083,.175,.085),.71)
        oval(ankle,3,(0,-.035,-.048),(.088,.064,.148),.48)
        oval(ankle,2,(0,.01,-.05),(.084,.05,.139),.62)
        oval(arm,2,(0,-.015,0),(.088,.098,.101),.8)
        oval(arm,1,(0,-.185,0),(.063,.134,.069))
        oval(elbow,3,(0,0,0),(.068,.067,.067))
        oval(elbow,0,(0,-.142,0),(.07,.125,.076),.75)
        oval(hand,1,(0,-.064,0),(.057,.092,.073),.72)
        oval(hand,1,(-sign*.044,-.047,-.061),(.03,.057,.032))
    joints = list(range(len(nodes)))
    inv = array([(1,0,0,0,0,1,0,0,0,0,1,0,-x,-y,-z,1) for x,y,z in origins],"MAT4")
    nodes.append(dict(mesh=0,skin=0))
    for label in ("Walk","Salute"):
        samplers, channels = [], []
        def channel(name,key,values):
            size = len(values)
            i = next(i for i,n in enumerate(nodes) if n.get("name")==name)
            times = array([(k/(size-1),) for k in range(size)],"SCALAR",bounds=True)
            out = array(values,"VEC3" if key=="translation" else "VEC4")
            channels.append(dict(sampler=len(samplers),target=dict(node=i,path=key)))
            samplers.append(dict(input=times,output=out))
        def rotate(name, angles, axis=0):
            values = []
            for angle in angles:
                q = [0,0,0,cos(angle/2)]
                q[axis] = sin(angle/2)
                values.append(q)
            channel(name,"rotation",values)
        steps = [k/30 for k in range(31)]
        walking = label=="Walk"
        channel("root","translation",[(0,0,0),(0,0,-1.04 if walking else 0)])
        def height(t):
            return .92-.028*cos(4*pi*t) if walking else .92
        channel("hips","translation",[(0,height(t),0) for t in steps])
        rotate("chest",[.11*sin(2*pi*t) for t in steps],1)
        for sign,side in ((1,"L"),(-1,"R")):
            thighs,knees,arms = [],[],[]
            for t in steps:
                phase = (t + (.5 if sign<0 else 0))%1
                u = max(0,phase*2-1)
                z = -.26+phase*1.04-1.04*u*u*(3-2*u) if walking else 0
                y = height(t)-.10-.125*sin(u*pi)**2 if walking else height(t)-.10
                angle = acos(min(1,(z*z+y*y)**.5/.88))
                thighs.append(atan2(-z,y)+angle)
                knees.append(-2*angle)
                arms.append(-sign*(.09 if reference else .44)*cos(2*pi*t) if walking else .04)
            rotate("upper_leg."+side, thighs)
            rotate("knee."+side, knees)
            rotate("foot."+side,[-a-b for a,b in zip(thighs,knees)])
            if correction and not walking and side=="R":
                # Bring the elbow forward as the hand rises and ease it back
                # slightly later. Leave both endpoints and the other joints alone.
                arms = [.04+.55*sin(pi*t)**2+.13*sin(pi*t)**2*sin(2*pi*(t-.5)) for t in steps]
            rotate("arm."+side, arms)
            if not walking and side=="R":
                rotate("elbow.R",[.27+2.25*sin(pi*t)**2 for t in steps])
                rotate("hand.R",[(.05 if reference else .45)*sin(6*pi*t)*sin(pi*t)**2 for t in steps],2)
            else:
                rotate("elbow."+side,[.23,.23])
        animations.append(dict(name=label,channels=channels,samplers=samplers))
    doc = dict(asset=dict(version="2.0"),scene=0,scenes=[dict(nodes=[root,len(nodes)-1])],
               nodes=nodes,meshes=[dict(primitives=primitives)],materials=colors,
               skins=[dict(joints=joints,inverseBindMatrices=inv)],animations=animations,
               buffers=[dict(byteLength=len(data))],bufferViews=views,accessors=accessors)
    header = json.dumps(doc,separators=(",",":")).encode()
    header += b" "*(-len(header)%4)
    data.extend(bytes(-len(data)%4))
    return (struct.pack("<4sIIII",b"glTF",2,28+len(header)+len(data),len(header),0x4e4f534a)
            +header+struct.pack("<I4s",len(data),b"BIN\0")+data)


def generate(folder):
    folder.mkdir(parents=True,exist_ok=False)
    current = build()
    (folder/"current.glb").write_bytes(current)
    (folder/"reference.glb").write_bytes(build(True))
    correction = build(correction=True)
    (folder/"correction.glb").write_bytes(correction)
    plan = dict(fps=30,glb_sha256=hashlib.sha256(current).hexdigest(),
                clips=[dict(name="Walk",frames=30,loop=True,plants=[["L",0,15],["R",15,30]]),
                       dict(name="Salute",frames=30,loop=True,plants=[["L",0,30],["R",0,30]])])
    (folder/"plan.json").write_text(json.dumps(plan,indent=2),encoding="utf-8")
    # The correction only touches the right arm, so the support schedule is unchanged.
    plan["glb_sha256"] = hashlib.sha256(correction).hexdigest()
    (folder/"correction.json").write_text(json.dumps(plan,indent=2),encoding="utf-8")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_folder",type=Path)
    generate(parser.parse_args().new_folder)

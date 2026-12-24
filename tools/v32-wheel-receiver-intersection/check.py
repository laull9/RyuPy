"""v32 冲突范围：原 wheel 正例保持真实资源、另用实际receiver图证明两个权限不能混用。"""
import json,os,runpy,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
q=runpy.run_path(str(ROOT/"tools/v30-wheel-combination/supplement.py"))
g=q["main"].__globals__
W,G,V,v28=g["W"],g["G"],g["V"],g["v28"]
from hard_pe import callarg

case,src,site,anchor,selected,archive,request,legacy=g["setup"]("independent_wheel")
graph={"entry.py":W["TZ_ENTRY"]}
G["write_graph"](src,graph);entry=src/"entry.py"
oracle=G["cp_ref"](src,entry,site,"standalone_wheel")
rejections=[]
for label,before in (("receiver-before-wheel",True),("receiver-after-wheel",False)):
    out=src/label
    cmd=W["wheel_cli"](entry,site,anchor,request,out)
    i=cmd.index("--wheel-resources")
    cmd.insert(i if before else i+2,"--experimental-native-star-receiver")
    r=W["invoke"](cmd,src,W["env"],300)
    print("V32_ACTUAL_CLI_WHEEL_RECEIVER_INTERSECTION",label,W["receipt"](r),flush=True)
    assert r.returncode==1 and not r.stdout and "--wheel-resources 不接受provider/额外数据或实验性来源权限".encode() in r.stderr
    G["absent"](out);rejections.append(r.stderr)
assert len(rejections)==2 and rejections[0]==rejections[1]

out=src/"wheel-positive"
r=W["invoke"](W["wheel_cli"](entry,site,anchor,request,out),src,W["env"],1200)
print("V32_INDEPENDENT_WHEEL_BUILD",W["receipt"](r),flush=True);assert r.returncode==0
dist,m,inventory,rsp=W["verify_aot"](out,"entry")
pe=v28["stage_inputs"](out,"v32_independent_wheel")
W["verify_wheel_manifest"](dist,m,inventory,archive,site,anchor,selected)
methods=g["audit"](pe,m,graph,"wheel_independent","v32_independent_wheel","wheel")
assert not any(callarg(i,name,"PyModuleInstances") for x in methods for i in x["IL"]
               for name in ("BindReceiverStarSite","ImportReceiverStar"))
dest=case/"moved";shutil.move(dist,dest)
assert W["strict_inventory"](dest,"entry")== (m,inventory)
assert entry.read_bytes()==graph["entry.py"].encode()
shutil.rmtree(src);assert not src.exists()
p,ld=W["run_direct"](dest/"entry",case/"run",case/"tmp",case/"ld")
assert W["strict_inventory"](dest,"entry")== (m,inventory)
assert W["eq"](p,oracle),W["receipt"](p)
print("V32_INDEPENDENT_WHEEL_MOVED_TRUE_CP",W["receipt"](p),ld,flush=True)

# 保持两个旧正例不变；仅这组新负控让真实已加载source与合法wheel请求同时存在。
case,src,site,anchor,selected,archive,request,legacy=g["setup"]("linked_receiver_wheel_negative")
original=runpy.run_path(str(ROOT/"tests/validation/hybrid_native_receiver/check.py"))["CASES"]["ordered_star"]["files"]
files=dict(original)
files["entry.py"]+="\nimport tzdata.zoneinfo\n"+W["TZ_ENTRY"]
G["write_graph"](src,files)
oracle=G["cp_ref"](src,src/"entry.py",site,"linked_intersection")
print("V32_REAL_LINKED_NEGATIVE_SOURCE_CP",W["receipt"](oracle),flush=True)
spec=Path(os.environ["V32_INTERSECTION_SPEC"])
spec.write_text(json.dumps(dict(entry=str(src/"entry.py"),site=str(site),request=str(request),out=str(case/"driver-out")),indent=2))
print("V32_ACTUAL_LINKED_INPUTS",str(spec),flush=True)

"""从实际 PE 解码根类冷调用及两个后续发布字段，而非只用编译器文本dump。"""
import json,re,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def run(*argv):return subprocess.check_output(argv,stderr=subprocess.PIPE)
def main():
    old,default,named,out=map(lambda p:Path(p).resolve(),sys.argv[1:]);out.mkdir(parents=True)
    tool=out/"tool";tool.mkdir();base=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(base/f,tool/f)
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def read(cli,case,tag):
        src=out/(case+".py");shutil.copyfile(HERE/src.name,src)
        target=out/(tag+"-"+case);run(cli,"--native","build",src,"-o",target)
        return json.loads(run("dotnet",reader,target/"internal"/(case+".dll")))["Methods"]
    def norm(rows):
        return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    a,b,c=[read(cli,"literal",tag) for cli,tag in ((old,"old"),(default,"default"),(named,"named"))]
    assert norm(a)==norm(b)==norm(c),"普通无候选字面量类的物理 PE 不应改动"
    a,b,c=[read(cli,"main",tag) for cli,tag in ((old,"old"),(default,"default"),(named,"named"))]
    assert norm(a)==norm(b),"默认用户 PE 不应改动"
    hits=[(m,index) for m in c for index,ins in enumerate(m["IL"])
          if ins["Op"]=="call" and "PyOps::FinalizeOrdinarySetNameRoot[" in str(ins["Arg"])]
    assert len(hits)==1,hits
    m,index=hits[0];il=m["IL"];call=il[index]
    assert call["CallArgs"]==1 and call["CallReturns"] is False
    def slot(ins,prefix):
        op=ins["Op"]
        if op.startswith(prefix+".") and op[-1].isdigit():return int(op[-1])
        return ins["Arg"] if op in (prefix,prefix+".s") else None
    def local(ins):return slot(ins,"ldloc")
    owner=local(il[index-1]);assert owner is not None
    stores=[(j,i) for j,i in enumerate(il) if i["Op"]=="stsfld" and re.search(r"__mv\d+_Owner:",str(i["Arg"]))]
    # 源程序无旧Owner值。编译器在入口先写一个未绑定哨兵，此非类发布。
    # 反追实际栈生产者：只接受权威 Unbound() 的直接结果或无分支间隔的最近局部写。
    before=[(j,i) for j,i in stores if j<index]
    public=[(j,i) for j,i in stores if j>index]
    assert len(before)==len(public)==1 and before[0][1]["Arg"]==public[0][1]["Arg"],stores
    prior=before[0][0]
    producer=il[prior-1]
    if local(producer) is not None:
        initlocal=local(producer)
        writes=[j for j,i in enumerate(il[:prior]) if slot(i,"stloc")==initlocal]
        assert writes and writes[-1]>0,(producer,il[:prior])
        start=writes[-1]
        assert not any(i["Op"].startswith(("br","leave","switch")) for i in il[start:prior]),il[start:prior]
        producer=il[start-1]
    assert producer["Op"]=="call" and "PyErrors::Unbound[" in str(producer["Arg"]) and producer["CallArgs"]==0 and producer["CallReturns"] is True,(producer,il[max(0,prior-12):prior+1])
    print("公开槽的唯一前置写源于真实 Unbound()，IL",producer["Offset"],"->",before[0][1]["Offset"])
    internal=[(j,i) for j,i in enumerate(il) if index<j<public[0][0] and i["Op"]=="stsfld"
              and "__class_" in str(i["Arg"]) and local(il[j-1])==owner]
    assert len(internal)==1 and all(i["Arg"] not in [x["Arg"] for x in il[:index] if x["Op"]=="stsfld"] for _,i in internal),internal
    pubsource=il[public[0][0]-1]
    assert local(pubsource)==owner or (pubsource["Op"]=="ldsfld" and pubsource["Arg"]==internal[0][1]["Arg"]),pubsource
    assert any(i["Op"]=="call" and any(f"{owner}::SetAttr[" in str(i["Arg"]) for owner in ("PyOps","PyPic")) for i in il[:index])
    print("实际 PE：owner local",owner,"callback",call["Offset"],"internal",internal[0][1]["Offset"],"public",public[0][1]["Offset"],"严格后置；默认和字面量类 PE 物理不变")
if __name__=="__main__":main()

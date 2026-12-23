"""实际 PE 的符号化 IL，不以 CLI dump 文本或物理 token 差异猜热路径。"""
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent

def run(*argv):
    return subprocess.check_output(argv,stderr=subprocess.PIPE)

def main():
    default,old_exp,new_exp,out=map(lambda p:Path(p).resolve(),sys.argv[1:])
    out.mkdir(parents=True);tool=out/"tool";tool.mkdir()
    src=out/"main.py";shutil.copyfile(HERE/"plain.py",src)
    base=HERE.parents[1]/"validation/foreach_pe_audit"
    shutil.copyfile(base/"PeAudit.csproj",tool/"PeAudit.csproj")
    body=(base/"Program.cs").read_text();anchor="var m=r.GetMethodDefinition(h); var b="
    assert body.count(anchor)==1
    selected="""var m=r.GetMethodDefinition(h);
            var owner=r.GetString(r.GetTypeDefinition(m.GetDeclaringType()).Name);
            var name=r.GetString(m.Name);
            if(args.Length==2 && !((owner=="PyOps" && name is ("Binary" or "BinaryCore" or "Compare" or "Unary" or "Order" or "Truthy" or "TryBinaryMagic" or "CompareValue" or "TryRichCompare"))
              || (owner=="PyHash" && name is ("EqualCore" or "GeneralEqual" or "GeneralHash" or "Of"))
              || (owner=="PyInt" && name is ("IsInt" or "TryI64" or "ToBigInteger" or "Add" or "Compare"))
              || (owner=="PyPic" && name is ("Binary" or "Compare" or "Unary" or "KindOf" or "BinarySlow" or "CompareSlow"))
              || (owner=="PyObject" && name is ("TryMethod" or "TryMethod1" or "TryGetNativeSpecial")))) continue;
            var b="""
    (tool/"Program.cs").write_text(body.replace(anchor,selected))
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def norm(path,*args):
        rows=json.loads(run("dotnet",reader,path,*args))["Methods"]
        return {r["Name"]: [r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],
             [(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    products=[]
    for arm,cli in (("default",default),("old-explicit",old_exp),("new-explicit",new_exp)):
        target=out/arm;run(cli,"--native","build",src,"-o",target)
        products.append((norm(target/"internal/main.dll"),norm(target/"internal/RyuPy.Runtime.dll","runtime")))
    (user,base),(old_user,old),(new_user,new)=products
    assert user==old_user==new_user
    keys=[key for key in base if not any("::"+x+"[" in key for x in ("Order","TryMethod","TryGetNativeSpecial"))]
    assert len(keys)>=15 and all(base[key]==new[key] for key in keys),[(k,base[k]==new[k]) for k in keys]
    for name in ("Binary","Compare","Order","GeneralEqual"):
        owner = "PyHash" if name == "GeneralEqual" else "PyOps"
        key,=[k for k in old if "RyuPy.Runtime."+owner+"::"+name+"[" in k]
        assert any("NormalizePair[" in str(i[-1]) for i in old[key][-1])
        assert not any("NormalizePair[" in str(i[-1]) for i in new[key][-1])
    key,=[k for k in new if "::TryMethod[" in k]
    il=new[key][-1]
    native=[idx for idx,(_,op,v) in enumerate(il) if op=="isinst" and str(v).endswith(".PyNativeObject")]
    gate=[idx for idx,(_,op,v) in enumerate(il) if op in ("call","callvirt") and "TryNumericSlot[" in str(v)]
    assert native and len(gate)==1 and native[0]<gate[0],(native,gate)
    # 确认真正静态叶子与动态 PIC 在实际用户 PE 中存在，不把注解当作静态证据。
    typed,=[row for k,row in user.items() if "::m0_total[" in k]
    dynamic,=[row for k,row in user.items() if "::m0_dynamic[" in k]
    assert typed[0].endswith("(Int64)->Int64") and any(op=="mul.ovf" for _,op,_ in typed[-1])
    assert any(op=="add.ovf" for _,op,_ in typed[-1])
    assert any("PyPic::Binary[" in str(v) for _,op,v in dynamic[-1] if op=="call")
    assert any("PyOps::CompareValue[" in str(v) for _,op,v in dynamic[-1] if op=="call")
    for case in ("numeric","poly"):
        source=out/(case+".py");shutil.copyfile(HERE/source.name,source)
        sides=[]
        for arm,cli in (("old",old_exp),("new",new_exp)):
            target=out/(arm+"-"+case);run(cli,"--native","build",source,"-o",target)
            sides.append(norm(target/"internal"/(case+".dll")))
        assert sides[0]==sides[1],case
        print("派生数值和用户回调实际程序 PE 不变",case)
    calls=[v for row in user.values() for _,op,v in row[-1] if op in ("call","callvirt")]
    print("真实用户 PE 不变；动态 Binary/Compare/Unary/GeneralHash 及普通数值路径同默认",len(keys),
          hashlib.sha256(json.dumps([new[k] for k in sorted(keys)],sort_keys=True).encode()).hexdigest())
    print("用户 PE 原生数值调用",sum("PyOps::Binary[" in str(v) for v in calls),
          sum("PyOps::Compare[" in str(v) for v in calls))
    print("Order 仅冷尾、TryMethod 仅 native 接点，不据 IL 宣称计时或默认晋升")
if __name__=="__main__": main()

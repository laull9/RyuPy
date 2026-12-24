"""精确v18三原math实物+旧标量对照，不把v17缺gcd/lcm计CP绿。"""
import hashlib,json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native
FIXTURES={"values":"m3_5_math_exact_values.py","callbacks":"m3_5_math_exact_callbacks.py","warnings":"m3_5_math_exact_warnings.py"}

def actual_runtime_audit(rt):
    def method(name):
        m=[m for m in rt["Methods"] if name in m["Name"]]
        assert len(m)==1,(name,[x["Name"] for x in m])
        return m[0]
    def calls(m,part):
        return [j for j,i in enumerate(m["IL"]) if i["Op"] in ("call","callvirt") and part in str(i["Arg"])]
    create=method("PyMathModule::CreateAttributes[")
    uses=calls(create,"PyMathExactIntegers::Create[")
    assert len(uses)==2,uses
    for at,name,constant in zip(uses,("gcd","lcm"),("ldc.i4.0","ldc.i4.1")):
        assert create["IL"][at-2]["Op"]=="ldstr" and create["IL"][at-2]["Arg"]==name
        assert create["IL"][at-1]["Op"]==constant
    calculate=method("PyMathExactIntegers::Calculate[")
    index=method("PyMathExactIntegers::Index[")
    indices=calls(calculate,"PyMathExactIntegers::Index[")
    reductions=calls(calculate,"GreatestCommonDivisor[")
    assert len(indices)==1 and len(reductions)==2 and indices[0]<min(reductions),(indices,reductions)
    zero_one=calls(calculate,"get_IsZero[")+calls(calculate,"get_IsOne[")
    assert zero_one and all(indices[0]<j for j in zero_one)
    assert calls(calculate,"PyInt::Box[")
    assert calls(index,"PyIndexSlot::TryInvoke[") and calls(index,"PyWarnings::IndexReturnedStrictSubclass[") and calls(index,"PyInt::ToBigInteger[")
    assert not any("PyMathConversion::Real" in str(i["Arg"]) for m in (calculate,index) for i in m["IL"])
    for m in (create,calculate,index):
        print("V18_MATH_RUNTIME_PE",m["Name"],[(i["Offset"],i["Op"],i["Arg"]) for i in m["IL"] if any(x in str(i["Arg"]) for x in ("PyMathExactIntegers","GreatestCommonDivisor","get_IsZero","get_IsOne","PyIndexSlot","IndexReturnedStrictSubclass","ToBigInteger","PyInt::Box"))],flush=True)
    return [create,calculate,index]

def main():
    old,new,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
    tool=proof/"tool";tool.mkdir(parents=True)
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(HERE.parents[1]/"validation/foreach_pe_audit"/f,tool/f)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    results={}
    cp_results={}
    def test(arm,case):
        cli=old if arm=="v17" else new
        evidence=proof/arm/case/"evidence";evidence.mkdir(parents=True)
        original=HERE/"legacy.py" if case=="legacy" else HERE.parents[1]/"e2e"/"phase3"/FIXTURES[case]
        print("V18_MATH_FROZEN_SOURCE",arm,case,hashlib.sha256(original.read_bytes()).hexdigest(),flush=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(original,src)
            cp=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(p.returncode==0 and not p.stderr for p in cp) and cp[0].stdout==cp[1].stdout,(case,cp)
            target=(0,cp[0].stdout,b"")
            for tag,p in zip(("cp312","cp39"),cp):
                (evidence/(tag+".stdout")).write_bytes(p.stdout)
                print("V18_MATH_CP",arm,case,tag,repr(p.stdout),flush=True)
            if case in cp_results:assert cp_results[case]==target
            cp_results[case]=target
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(case,arm,tag,row)
                print("V18_MATH_NATIVE",arm,case,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            actual=run("default",[cli,"run",src])
            for mode in ("0","1"):
                assert run("pic"+mode,[cli,"--native","run",src],dict(env,RYUPY_PIC=mode))==actual
            if arm=="v17" and case=="values":
                assert actual==(0,b"gcd missing\nlcm missing\n",b""),(arm,case,actual)
            else:
                assert actual==target,(arm,case,actual,target)
            results[arm,case]=actual
            assert run("pemade",[cli,"--native","build",src,"-o",root/"PE"])[0]==0
            pe=root/"PE"/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
            assert run("pe",["dotnet",pe])==actual
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (evidence/"physical-entry-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            refs=[(m["Name"],i["Offset"],i["Arg"]) for m in data["Methods"] for i in m["IL"] if i["Op"]=="ldstr" and i["Arg"] in ("math","gcd","lcm","sqrt","floor","__index__","warnings")]
            assert refs,(arm,case)
            print("V18_MATH_ENTRY_PE",arm,case,refs,flush=True)
            if arm=="v18" and case=="callbacks":
                runtime=root/"PE"/"internal"/"RyuPy.Runtime.dll";assert runtime.read_bytes()[:2]==b"MZ"
                rt=json.loads(subprocess.check_output(["dotnet",reader,runtime]))
                audited=actual_runtime_audit(rt)
                (evidence/"physical-runtime-math-pe.json").write_text(json.dumps(audited,ensure_ascii=False))
            b,exe=native.build(cli,src,[],root/"out",evidence,env);assert exe is not None,(arm,case,b)
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==actual,(arm,case,row,streams)
            print("V18_MATH_ACTUAL_MOVED",arm,case,"cp_match",actual==target,repr(actual),flush=True)
    failures=[]
    for arm,case in (("v17","legacy"),("v17","values"),("v18","values"),("v18","callbacks"),("v18","warnings"),("v18","legacy")):
        try:test(arm,case)
        except Exception:
            traceback.print_exc()
            failures.append((arm,case))
    print("V18_MATH_FAILURES",failures,flush=True)
    assert not failures and results["v17","legacy"]==results["v18","legacy"]

if __name__=="__main__":main()

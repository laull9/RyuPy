"""纯移动前后同源码、实物输出及完整生成方法指令比较；无运行时计分。"""
import hashlib,json,pathlib,re,shutil,subprocess,sys
root,old,work,audit,cp39,cp312=map(lambda p:pathlib.Path(p).resolve(),sys.argv[1:])
work.mkdir()
def exact(path):return path.read_text()
def norm(s):return re.sub(r"\s+","",s)
def segment(s,a,b):return s[s.index(a):s.index(b,s.index(a))]
driver="crates/ryupy-driver/src/"
mir="crates/ryupy-mir/src/"
base=exact(old/(driver+"lib.rs"));new=exact(root/(driver+"compile_unit.rs"))
assert norm(segment(base,"type CompileModuleInputs","/// 编译整个模块图"))==norm(new[new.index("type CompileModuleInputs"):].replace("pub(super) fn compile_module(","fn compile_module("))
base=exact(old/(driver+"linked_compile.rs"));new=exact(root/(driver+"linked_finish.rs"))
body=segment(base,'    trace.mark("begin", "link", "-");',"    Ok((linked, summaries, resource_plan))")
body=body.replace("named_plan.participants","participants").replace("validated_aot.as_ref().context","validated_aot.context").replace("&sources","sources").replace("&roots","roots").replace("&callable_units","callable_units").replace("&selected","selected").replace("for record in &registrations","for record in registrations")
# Rustfmt压缩此已缩短的实际调用时精确去掉单一尾逗号，不全局忽略语法差异。
assert body.count("&mut linked,\n    );")==1
body=body.replace("&mut linked,\n    );","&mut linked\n    );")
assert norm(body)==norm(segment(new,'    trace.mark("begin", "link", "-");',"    Ok(linked)"))
base=exact(old/(mir+"expr_builder.rs"));new=exact(root/(mir+"expr_builder_slots.rs"))
assert norm(segment(base,"    pub fn push_stmt(","    /// 当前函数的闭包环境操作数"))==norm(new[new.index("    pub fn push_stmt("):new.rfind("}")])
print("ACTUAL_MOVED_SOURCE_EQUIVALENT",flush=True)
def run(args,cwd=None,env=None):
    r=subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True)
    print("ACTUAL_REFACTOR",args[0],r.returncode,len(r.stdout),hashlib.sha256(r.stdout).hexdigest(),r.stderr[-400:],flush=True)
    assert r.returncode==0,(args,r.stdout,r.stderr)
    return r
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
source=work/"source";source.mkdir()
for n in ("entry.py","subject.py"):shutil.copy2(root/"tests/validation/frozen_callable_refactor"/n,source/n)
shutil.copy2(old/"tests/benchmarks/calls.py",source/"calls.py")
assert sha(source/"calls.py")==sha(root/"tests/benchmarks/calls.py")
products={}
for name in ("entry","calls"):
    script=source/(name+".py")
    oracle=run([cp39,"-EBS",script],source)
    other=run([cp312,"-EBS",script],source);assert (oracle.stdout,oracle.stderr)==(other.stdout,other.stderr) and not oracle.stderr
    images=[]
    for arm,repo in (("old",old),("new",root)):
        cli=repo/"target/debug/ryupy";r=run([cli,"--native","run",script],source);assert (r.stdout,r.stderr)==(oracle.stdout,oracle.stderr)
        out=work/(arm+"-"+name)
        run([cli,"--native","build",script,"--onefile","-o",out],source)
        rsp,=list((out/(name+".build")).rglob("*.ilc.rsp"))
        pe,=[pathlib.Path(x.removeprefix("-r:").strip('"')) for x in rsp.read_text().splitlines() if x.removeprefix("-r:").strip('"').endswith("/"+name+".dll")]
        image=json.loads(subprocess.check_output(["dotnet",audit,pe]));assert image["Sha256"].lower()==sha(pe)
        methods={m["Name"]:(m["Signature"],m["IL"]) for m in image["Methods"]}
        assert len(methods)==len(image["Methods"])
        images.append(methods)
        exe=out/(name+".onefile")/name
        assert list(exe.parent.iterdir())==[exe]
        moved=work/("moved-"+arm+"-"+name);moved.mkdir();app=moved/"app";shutil.copy2(exe,app)
        shutil.rmtree(out);products[arm,name]=(app,moved,oracle.stdout)
    assert images[0]==images[1],(name,[(k,images[0].get(k),images[1].get(k)) for k in set(images[0])|set(images[1]) if images[0].get(k)!=images[1].get(k)][:3])
    print("ACTUAL_IDENTICAL_ALL_GENERATED_METHODS",name,len(images[0]),flush=True)
shutil.rmtree(source)
for (arm,name),(app,moved,expected) in products.items():
    for n in ("empty","home","tmp"):(moved/n).mkdir()
    env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(moved/"home"),"TMPDIR":str(moved/"tmp"),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
    r=run([app],moved/"empty",env);assert r.stdout==expected and not r.stderr
    logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
    assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
    print("ACTUAL_MOVED_REFACTOR_ONEFILE",arm,name,sha(app),flush=True)
print("COMPLETE_REFACTOR_ZERO_SEMANTIC_CHANGE",flush=True)

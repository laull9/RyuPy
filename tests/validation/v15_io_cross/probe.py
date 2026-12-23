import hashlib, json, os, pathlib, shutil, subprocess, sys
p,work,cli,reader,cp39,cp312=map(pathlib.Path,sys.argv[1:])
work.mkdir()
def run(args, cwd=None, env=None):
    r=subprocess.run([str(a) for a in args],cwd=cwd,env=env,capture_output=True)
    print("ACTUAL",str(args[0]),r.returncode,r.stdout,r.stderr,flush=True)
    return r.returncode,r.stdout,r.stderr
def ok(args,cwd=None,env=None):
    c,o,e=run(args,cwd,env)
    assert c==0,(args,c,o,e)
    return o,e
native_only={
    "life_exclusions":b"utf8 uncertified stream refused []\nutf8 uncertified stream refused []\nascii uncertified stream refused []\nascii uncertified stream refused []\nlatin1 uncertified stream refused []\nlatin1 uncertified stream refused []\n",
}
cases={
 "lifecycle":p/"tests/e2e/phase3/stdlib_codec_stream_lifecycle.py",
 "identity":p/"tests/e2e/phase3/stdlib_bytesio_close_binding.py",
 "life_exclusions":p/"tests/validation/native_codec_registry/lifecycle_exclusions.py",
 "native_io_refuse":p/"tests/validation/native_io_declaration/refuse.py",
 "cross":p/"tests/validation/v15_io_cross/cross.py",
}
for k,src in cases.items():
    d=work/k;d.mkdir();f=d/(k+".py");shutil.copyfile(src,f)
    print("EXACT_SOURCE",k,hashlib.sha256(src.read_bytes()).hexdigest(),flush=True)
    if k in native_only: expected=native_only[k]
    elif k=="native_io_refuse":
        expected=(b"constructor refused False b'data'\ncustom allocator refused False b'data'\nroot allocator refused False b'data'\nnative descriptor refused False b'data'\nroot descriptor refused False b'data'\ninstance callbacks []\ndescriptor refused True ['body']\nstorage still usable b'data'\n")
    else:
        expected,e=ok([cp39,"-EBS",f]); assert not e
        other,e=ok([cp312,"-EBS",f]);assert other==expected and not e
    o,e=ok([cli,"--native","run",f],d);assert o==expected and not e,(k,o,expected,e)
    out=d/"out";ok([cli,"--native","build",f,"--onefile","-o",out],d)
    rsp=list((out/(k+".build")).rglob("*.ilc.rsp"));assert len(rsp)==1
    refs=[v.strip().removeprefix("-r:").strip('"') for v in rsp[0].read_text().splitlines()]
    actual=[pathlib.Path(v) for v in refs if v.endswith("/"+k+".dll")]
    assert len(actual)==1 and actual[0].is_file()
    pe=json.loads(subprocess.check_output(["dotnet",reader,actual[0]]))
    ins=[i for m in pe["Methods"] for i in m["IL"]]
    print("ACTUAL_ILC_PE",k,hashlib.sha256(actual[0].read_bytes()).hexdigest(),len(ins),flush=True)
    if k=="cross":
        calls=[str(i["Arg"]) for i in ins if i["Op"]=="call"]
        for name in ("PyModules::Import[","PyOps::ClassNamespaceGet[","PyOps::IterStart[","PyOps::FinalizeOrdinaryClass[","PyModuleInstances::ClassCellGuard["):
            assert any(name in i for i in calls),(name,calls)
    if k=="native_io_refuse":
        assert any("ValidatePreparedSingleBase" in str(i["Arg"]) for i in ins)
    moved=work/("moved-"+k);moved.mkdir()
    src_exe=out/(k+".onefile")/k;assert list(src_exe.parent.iterdir())==[src_exe]
    app=moved/"app";shutil.copy2(src_exe,app);shutil.rmtree(d)
    empty=moved/"empty";empty.mkdir();home=moved/"home";home.mkdir();tmp=moved/"tmp";tmp.mkdir()
    env={"PATH":"","LC_ALL":"C.UTF-8","HOME":str(home),"TMPDIR":str(tmp),"PYTHONHOME":"/absent","DOTNET_ROOT":"/absent","LD_DEBUG":"libs","LD_DEBUG_OUTPUT":str(moved/"ld")}
    o,e=ok([app],empty,env);assert o==expected and not e,(k,o,expected,e)
    logs=list(moved.glob("ld.*"));assert len(logs)>=2 and all(x.stat().st_size for x in logs)
    assert not any(token in x.read_text(errors="replace").lower() for x in logs for token in ("libpython","ryupy.cpython","libcoreclr","libhostfxr"))
    print("ACTUAL_MOVED",k,hashlib.sha256(app.read_bytes()).hexdigest(),len(o),flush=True)
for k in ("derived_import_guard","derived_generator_guard"):
    d=work/k;d.mkdir();f=d/(k+".py");shutil.copyfile(p/"tests/validation/v15_io_cross"/(k+".py"),f)
    for args in ([cli,"--native","run",f],[cli,"--native","build",f,"--onefile","-o",d/"out"]):
        c,o,e=run(args,d);assert c!=0 and not o and b"E0100" in e
    assert not any(d.rglob("*.ilc.rsp")) and not any(d.rglob("*.dll"))
print("ALL_REAL_LIFECYCLE_CROSS_GUARDS_COMPLETE")

"""固定源码、原入口及编译器能力独立审计；失败只登记，不计成项目成功。"""
import hashlib,os,pathlib,subprocess,sys,json
root,out=map(pathlib.Path,sys.argv[1:3]); phase=sys.argv[3];projectdir=root/"tests/projects"
sys.path.insert(0,str(root/"tests"))
from fetch_projects import download,extract,package_root
names=["six","attrs","networkx"]; sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins={a[0]:a[1:] for line in (projectdir/"lock.tsv").read_text().splitlines() if line and not line.startswith("#") for a in [line.split("\t")] if a[0] in names}
def run(cmd,env):
    r=subprocess.run(cmd,cwd=out,env=env,capture_output=True,timeout=180)
    return r.returncode,r.stdout,r.stderr
def tree(path):
    h=hashlib.sha256()
    for f in sorted(path.rglob("*")):
        if f.is_file():h.update(f.relative_to(path).as_posix().encode()+b"\0"+bytes.fromhex(sha(f)))
    return h.hexdigest()
def cases():
    for name in names:
        version,archive,digest,url=pins[name];dst=out/(name+"-"+version)
        if phase=="prepare":
            a=out/archive;assert download(url,a)==digest;extract(a,dst)
        yield name,projectdir/"entries"/(name+"_sample.py"),package_root(dst)
def oracle(ver,name,entry,path):
    exe=subprocess.check_output(["uv","python","find","--managed-python",ver],text=True).strip()
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",PYTHONPATH=str(path),PYTHONHASHSEED="0",PYTHON_COLORS="0"); return run([exe,"-SB",str(entry)],env)
if phase=="prepare":
    out.mkdir(exist_ok=False)
    for name,entry,path in cases():
        print("ORIGINAL",name,sha(entry),tree(path),path,flush=True)
        (out/(name+".tree")).write_text(tree(path))
        for ver in ["3.9.25","3.12.13"]:
            # NetworkX 3.3 自声明 >=3.10；不能把越界解释器计作验收。
            if name=="networkx" and ver.startswith("3.9"):print("CP_INELIGIBLE",name,ver);continue
            rc,stdout,stderr=oracle(ver,name,entry,path);print("CP",name,ver,rc,stdout.decode()[:380],stderr.decode()[:350]);assert rc==0 and not stderr
            a=out/(name+".stdout")
            if a.exists():assert a.read_bytes()==stdout
            a.write_bytes(stdout)
        assert tree(path)==(out/(name+".tree")).read_text()
else:
    records=[json.loads(l) for l in (out/(phase+".jsonl")).read_text().splitlines()]
    [features]=[x["features"] for x in records if x.get("reason")=="compiler-artifact" and x["target"]["name"]=="ryupy_driver"]
    assert ("native-compile-units" in features)==(phase!="default")
    assert ("native-dataclass-templates" in features)==(phase=="combined")
    cli=root/"target/debug/ryupy";print("CLI",phase,sha(cli),features)
    for name,entry,path in cases():
        assert tree(path)==(out/(name+".tree")).read_text()
        env={k:os.environ[k] for k in ("PATH","HOME","DOTNET_ROOT","TMPDIR","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation","MSBUILDDISABLENODEREUSE") if k in os.environ};env.update(NO_COLOR="1",LC_ALL="C.UTF-8")
        rc,stdout,stderr=run([str(cli),"--native","run",str(entry),"-I",str(path)],env)
        a=out/(phase+"-"+name);a.with_suffix(".err").write_bytes(stderr)
        print("FRONTIER",phase,name,"rc",rc,"matches",rc==0 and stdout==(out/(name+".stdout")).read_bytes() and not stderr,"source",sha(entry))
        print("FIRST",stderr.decode(errors="replace")[:1550] if rc else stdout.decode()[:500])
        if rc: assert ("[E0" in stderr.decode(errors="replace") or "Error:" in stderr.decode(errors="replace")),stderr[:500]
        assert tree(path)==(out/(name+".tree")).read_text()

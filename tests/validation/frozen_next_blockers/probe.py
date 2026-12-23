"""Frozen original attrs/NetworkX diagnosis on exact product; explicit features are not a promotion gate."""
import hashlib, json, os, shutil, subprocess, sys, tarfile, tempfile, urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/"tests"))
from project_gate_contract import load_inputs,audit_sources,stderr_matches
from run_projects_baseline import source_dirs
import run_projects_onefile as native

def main():
    default, attrs, nx, out=map(lambda p:Path(p).resolve(),sys.argv[1:]);out.mkdir(parents=True)
    assert sys.version_info[:3]==(3,12,13)
    _,allrows=load_inputs(ROOT)
    targets={row["id"]:row for row in allrows if row["id"] in ("attrs","networkx")}
    assert set(targets)=={"attrs","networkx"} and all(r["deps"]=="-" for r in targets.values())
    store=out/"store"
    (store/"_dist").mkdir(parents=True)
    archives={}
    for line in (ROOT/"tests/projects/lock.tsv").read_text().splitlines():
        if not line or line.startswith("#"): continue
        parts=line.split("\t")
        if len(parts)!=5 or parts[0] not in targets: continue
        name,version,archive,digest,url=parts;r=targets[name]
        assert version==r["version"] and url.startswith("https://files.pythonhosted.org/")
        ar=store/"_dist"/archive
        with urllib.request.urlopen(url,timeout=60) as response, ar.open("xb") as fp:shutil.copyfileobj(response,fp)
        assert hashlib.sha256(ar.read_bytes()).hexdigest()==digest,(name,version,digest)
        dest=store/f"{name}-{version}";dest.mkdir()
        with tarfile.open(ar,"r:gz") as tf:tf.extractall(dest,filter="data")
        archives[name,version]=archive
        print("locked original",name,version,archive,digest,flush=True)
    assert len(archives)==2
    audit_sources(ROOT,store,list(targets.values()))
    env={k:os.environ[k] for k in ("PATH","HOME","TMPDIR","DOTNET_ROOT") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1",MSBUILDDISABLENODEREUSE="1",DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1",UseSharedCompilation="false")
    arms={"attrs":("native-int-subclass",attrs), "networkx":("native-abc-views,native-linked-diamond,native-dataclass-templates",nx)}
    for pid,row in targets.items():
        for label,cli in (("default",default),arms[pid]):
            case=out/pid/("default" if label=="default" else "experimental")
            case.mkdir(parents=True)
            print("START",pid,label,"CLI_SHA256",hashlib.sha256(cli.read_bytes()).hexdigest(),flush=True)
            with tempfile.TemporaryDirectory(dir=case) as d:
                workspace=Path(d);s=workspace/"sources";(s/"_dist").mkdir(parents=True)
                package=f"{row['pypi']}-{row['version']}"
                shutil.copytree(store/package,s/package)
                archive=archives[row["pypi"],row["version"]]
                shutil.copyfile(store/"_dist"/archive,s/"_dist"/archive)
                audit_sources(ROOT,s,[row])
                paths=source_dirs([row],s)
                src=workspace/Path(row["entry"]).name
                original=ROOT/"tests/projects"/row["entry"]
                shutil.copyfile(original,src)
                assert src.read_bytes()==original.read_bytes()
                cp=subprocess.run([sys.executable,"-SB",src],cwd=workspace,env={**env,"PYTHONPATH":os.pathsep.join(paths),"PYTHONHASHSEED":"0"},capture_output=True,timeout=90)
                assert cp.returncode==0,(pid,cp.returncode,cp.stderr)
                (case/"cp.stdout").write_bytes(cp.stdout)
                (case/"cp.stderr").write_bytes(cp.stderr)
                cmd=[cli,"--native","run",src]
                for path in paths:cmd.extend(("-I",path))
                jit=subprocess.run(cmd,cwd=workspace,env=env,capture_output=True,timeout=180)
                (case/"jit.stdout").write_bytes(jit.stdout);(case/"jit.stderr").write_bytes(jit.stderr)
                matched=jit.returncode==0 and jit.stdout==cp.stdout and stderr_matches(jit.stderr,cp.stderr)
                print("JIT",pid,label,"exit",jit.returncode,"exact",matched,"cp bytes",len(cp.stdout),"actual bytes",len(jit.stdout),flush=True)
                if not matched: print(jit.stderr.decode(errors="replace")[:10000],flush=True)
            result=native.run_case(cli,Path(sys.executable),store,env,row,archives,case/"onefile")
            print("ONEFILE",pid,label,json.dumps(result,ensure_ascii=False),flush=True)
            for name in ("build.stderr","native.stderr"):
                p=case/"onefile"/"evidence"/name
                if p.is_file() and result["status"]!="native":print(name,p.read_text(errors="replace")[:10000],flush=True)
    # Never alter the frozen project store or report a compatibility fraction. The real fixture result is mode-specific.
    print("EXPLICIT_FEATURE_ORIGINAL_ENTRY_DIAGNOSTIC_NO_PROMOTION",flush=True)
if __name__=="__main__":main()

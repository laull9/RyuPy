"""Diagnostic only: two unchanged original projects from the actual fixed-20 lock."""
import ast
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path
import sys
import uuid

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"tests"))
from fetch_projects import download,extract
from project_gate_contract import audit_sources,load_inputs,validate_result
from run_projects_baseline import source_dirs
from run_projects_gate import run_process
from run_projects_onefile import run_case

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def static_graph(path,store,seen,follow=True):
    if not path.is_file() or path in seen:
        return
    assert path.is_relative_to(store),path
    seen.add(path)
    module=ast.parse(path.read_bytes())
    imports=sorted((n.lineno,ast.unparse(n),isinstance(n,ast.ImportFrom) and any(a.name=="*" for a in n.names)) for n in ast.walk(module) if isinstance(n,(ast.Import,ast.ImportFrom)))
    top=Counter(type(n).__name__ for n in module.body)
    print("AUDITED_STATIC_SOURCE",str(path.relative_to(store)),sha(path),"top",dict(top),"imports",imports,flush=True)
    if follow:
        for node in module.body:
            if isinstance(node,ast.ImportFrom) and node.level and node.module and any(x.name=="*" for x in node.names):
                target=path.parent
                for _ in range(node.level-1):target=target.parent
                target=target.joinpath(*node.module.split("."))
                for candidate in (target.with_suffix(".py"),target/"__init__.py"):
                    if candidate.is_file():
                        print("AUDITED_RELATIVE_STAR_EDGE",str(path.relative_to(store)),node.lineno,str(candidate.relative_to(store)),flush=True)
                        static_graph(candidate,store,seen,False)

def main():
    runner,cli,python,runtime,store,out=map(lambda p:Path(p).resolve(),sys.argv[1:])
    _,all_rows=load_inputs(ROOT)
    rows=[r for r in all_rows if r["id"] in {"pyparsing","python-dateutil"}]
    assert {r["id"] for r in rows}=={"pyparsing","python-dateutil"}
    packages={(r["pypi"],r["version"]) for r in rows}
    for r in rows:
        if r["deps"]!="-":packages.update(tuple(d.strip().split("==")) for d in r["deps"].split(","))
    (store/"_dist").mkdir(parents=True)
    archives={}
    for line in (ROOT/"tests/projects/lock.tsv").read_text().splitlines():
        if not line or line.startswith("#"):continue
        name,version,archive,expected,url=line.split("\t")
        if (name,version) not in packages:continue
        assert url.startswith("https://files.pythonhosted.org/") and Path(archive).name==archive
        dst=store/"_dist"/archive
        assert download(url,dst)==expected
        extract(dst,store/(name+"-"+version))
        archives[name,version]=archive
    assert packages==set(archives)
    sources,_=audit_sources(ROOT,store,rows)
    print("LOCKED_SOURCE_RECEIPT",{k:(v["archive_sha256"],len(v["files"])) for k,v in sources.items()},flush=True)
    out.mkdir();runtime_bytes=runtime.read_bytes()
    env={k:v for k,v in os.environ.items() if k in {"PATH","HOME","USER","SYSTEMROOT","DOTNET_ROOT","DOTNET_ROOT_X64","TMPDIR"}}
    import shutil
    env.update(PYTHON=str(python),PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0",PYTHON_COLORS="0",NO_COLOR="1",DOTNET=shutil.which("dotnet"),RYUPY_RUNTIME_DIR=str(runtime.parent))
    tools={str(p):sha(p) for p in (runner,cli,python,runtime)}
    for project in rows:
        pid=project["id"];entry=ROOT/"tests/projects"/project["entry"]
        case=out/pid;case.mkdir()
        cpdir=case/"cp-cwd";cpdir.mkdir()
        cp_env={**env,"PYTHONPATH":os.pathsep.join(source_dirs([project],store))}
        cp=run_process([python,"-SB",entry],cpdir,cp_env,case/"cp",60,case)
        oracle={"entry":str(entry),"exit":cp["exit"],"stdout":(case/"cp.stdout").read_bytes(),"stderr":(case/"cp.stderr").read_bytes()}
        runid=uuid.uuid4().hex
        reported=run_process([runner,"--only",pid,"--source-store",store,"--out-dir",case/"native","--run-id",runid],ROOT,env,case/"runner",180,case,check=False)
        native=case/"native"/pid
        report,=map(json.loads,(case/"native/projects.jsonl").read_text().splitlines())
        validate_result(report,project,runid,native,oracle,runtime_bytes)
        assert reported["exit"]==0 and not reported["failure"] and report["status"]=="unsupported"
        diag=(native/"compile.diagnostics.txt").read_text()
        print("ORIGINAL_JIT",pid,"entry",str(entry.relative_to(ROOT)),sha(entry),"CP",oracle["exit"],repr(oracle["stdout"]),repr(oracle["stderr"]),flush=True)
        print(diag,flush=True)
        plan=json.loads((native/"module-environment.json").read_text())
        print("ACTUAL_MODULE_ENVIRONMENT_REPORT",pid,json.dumps(plan,ensure_ascii=False),flush=True)
        seen=set()
        for m in re.finditer(r"\[\s+([^\n]+\.py):(\d+):(\d+)\s+\]",diag):
            file=Path(m.group(1)).resolve()
            if file.is_relative_to(store):static_graph(file,store,seen)
        aot=run_case(cli,python,store,env,project,archives,case/"aot")
        err=(case/"aot/evidence/build.stderr").read_bytes()
        cp2=(case/"aot/evidence/cp.stdout").read_bytes()
        assert aot["status"]=="unsupported" and aot["build_exit"]==1 and cp2==oracle["stdout"]
        print("ORIGINAL_ONEFILE_NO_PE",pid,aot,repr(err),flush=True)
    assert audit_sources(ROOT,store,rows)[0]==sources
    assert all(sha(Path(p))==v for p,v in tools.items())
    print("READONLY_TWO_PROJECT_DIAGNOSTIC_NOT_COMPATIBILITY_SCORE",flush=True)
if __name__=="__main__":main()

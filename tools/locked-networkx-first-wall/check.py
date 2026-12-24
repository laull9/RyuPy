"""One frozen NetworkX input: exact NativeAOT first-error diagnosis, not a coverage gate."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT,CLI,OUT=map(lambda p: Path(p).resolve(),sys.argv[1:])
assert sys.version_info[:3]==(3,12,13) and __debug__
assert not OUT.is_relative_to(ROOT)
OUT.mkdir()
sys.path.insert(0,str(ROOT/"tests"))
from fetch_projects import download, extract
from project_gate_contract import audit_sources,load_inputs
import run_projects_onefile as gate
assert gate.host_rid()=="linux-x64"
digest=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
head="cf75ad50fbd187e4ee0bf47ab06658dea5974fd1"
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()==head
assert subprocess.check_output(["git","rev-parse","HEAD^{tree}"],cwd=ROOT,text=True).strip()=="8cd563fb269d1d89882e3eccb45007a6efd999df"
identity=gate.candidate_identity(ROOT)
assert identity["head"]==head and not identity["status"],identity
assert subprocess.check_output(["dotnet","--version"],cwd=OUT,text=True).strip()=="10.0.403"
[project]=[r for r in load_inputs(ROOT)[1] if r["id"]=="networkx"]
assert (project["pypi"],project["version"],project["deps"],project["entry"])==("networkx","3.3","-","entries/networkx_sample.py"),project
entry=ROOT/"tests/projects"/project["entry"]
assert digest(entry)=="c3f37c255021e8236cbec71132ce2b09bcc2899c7cf18e5f52a91762271eb658"
[row]=[line.split("\t") for line in (ROOT/"tests/projects/lock.tsv").read_text().splitlines() if line.startswith("networkx\t3.3\t")]
name,version,filename,sha,url=row
assert filename=="networkx-3.3.tar.gz" and sha=="0c127d8b2f4865f59ae9cb8aafcd60b5c70f3241ebd66f7defad7c4ab90126c9" and url.startswith("https://files.pythonhosted.org/")
store=OUT/"store"
(store/"_dist").mkdir(parents=True)
archive=store/"_dist"/filename
assert download(url,archive)==sha
extract(archive,store/"networkx-3.3")
sources,[package_path]=audit_sources(ROOT,store,[project])
assert len(sources["networkx==3.3"]["files"])==878
package=Path(package_path).resolve(strict=True)
assert package.is_relative_to(store)
print("FROZEN_LOCK",name,version,filename,digest(archive),len(sources["networkx==3.3"]["files"]),"ENTRY_SHA",digest(entry),"CLI_SHA",digest(CLI),flush=True)

env={key:os.environ[key] for key in ("PATH","HOME","TMPDIR","DOTNET_ROOT") if key in os.environ}
env.update(LC_ALL="C.UTF-8",NO_COLOR="1",MSBUILDDISABLENODEREUSE="1",DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1",UseSharedCompilation="false")
# Read-only receipt around the original gate: observe actual absence/presence before its temp cleanup.
original_build=gate.build
def observe(cli, source_entry, paths, out, evidence, run_env):
    outrow,binary=original_build(cli,source_entry,paths,out,evidence,run_env)
    actual=[str(p.relative_to(out.parent)) for p in out.rglob("*") if p.is_file() and (p.name.endswith(".dll") or p.name.endswith(".ilc.rsp") or p.name==source_entry.stem)]
    audit_sources(ROOT,out.parent/"sources",[project])
    print("ACTUAL_PRE_CLEANUP_ARTIFACTS",json.dumps(actual),flush=True)
    if outrow.get("status")=="unsupported":
        assert not actual,(outrow,actual)
    (evidence/"actual-before-cleanup.json").write_text(json.dumps(actual)+"\n")
    return outrow,binary
gate.build=observe
case=OUT/"original-networkx"
cli_sha=digest(CLI)
result=gate.run_case(CLI,Path(sys.executable).resolve(strict=True),store,env,project,{("networkx","3.3"):filename},case)
assert digest(CLI)==cli_sha and gate.candidate_identity(ROOT)==identity
assert audit_sources(ROOT,store,[project])[0]==sources
ev=case/"evidence"
cp=(ev/"cp.stdout").read_bytes()
assert hashlib.sha256(cp).hexdigest()=="545e92bed156bbaf5ee36d9477441c7c734d03fc6f44017d5f642e878a5961b6" and not (ev/"cp.stderr").read_bytes()
print("ORIGINAL_CP",cp, "SHA",hashlib.sha256(cp).hexdigest(),flush=True)
print("ACTUAL_RESULT",json.dumps(result,ensure_ascii=False),flush=True)
print("ACTUAL_BUILD_COMMAND",(ev/"build.json").read_text(),flush=True)
stderr=(ev/"build.stderr").read_text(errors="strict")
print("ACTUAL_BUILD_STDERR_BEGIN",flush=True)
print(stderr,flush=True)
print("ACTUAL_BUILD_STDERR_END",flush=True)
assert result["status"] in {"unsupported","native"},result
if result["status"]=="native":
    print("NO_FIRST_STATIC_ERROR; original gate native result only",flush=True)
    sys.exit(0)
assert result["build_exit"]==1
matches=list(re.finditer(r"(?m)^\[E\d{4}\] Error:",stderr))
assert matches and matches[0].group().startswith("[E0100]")
block=stderr[matches[0].start():matches[1].start() if len(matches)>1 else None]
print("FIRST_E0100_BEGIN",flush=True)
print(block,flush=True)
print("FIRST_E0100_END",flush=True)
loc=re.search(r"(networkx/[A-Za-z0-9_./]+\.py):(\d+):(\d+)",block)
assert loc,block
relative,line,col=loc.group(1),int(loc.group(2)),int(loc.group(3))
source=package/relative
assert source.is_file() and source.resolve().is_relative_to(package)
data=source.read_text(encoding="utf-8")
module=ast.parse(data,filename=relative)
imports=[{"line":n.lineno,"source":ast.unparse(n)} for n in module.body if isinstance(n,(ast.Import,ast.ImportFrom))]
classes=[]
for n in ast.walk(module):
    if not isinstance(n,ast.ClassDef): continue
    stores=[]
    for stmt in n.body:
        if isinstance(stmt,(ast.Assign,ast.AnnAssign)):
            target=[ast.unparse(t) for t in stmt.targets] if isinstance(stmt,ast.Assign) else [ast.unparse(stmt.target)]
            rhs=stmt.value
            stores.append({"line":stmt.lineno,"targets":target,"kind":type(rhs).__name__ if rhs else None,"value":ast.unparse(rhs)[:240] if rhs else None})
    methods=[]
    for stmt in n.body:
        if isinstance(stmt,(ast.FunctionDef,ast.AsyncFunctionDef)):
            methods.append({"name":stmt.name,"line":stmt.lineno,"decorators":[ast.unparse(d) for d in stmt.decorator_list],"signature":ast.unparse(stmt.args)[:180]})
    classes.append({"name":n.name,"start":n.lineno,"end":n.end_lineno,"contains_diagnostic_start":n.lineno<=line<=n.end_lineno,
                    "bases":[ast.unparse(b) for b in n.bases],"keywords":[ast.unparse(k) for k in n.keywords],"decorators":[ast.unparse(d) for d in n.decorator_list],"stores":stores,"methods":methods})
print("LOCKED_DIAGNOSTIC_LOCATION",relative,line,col,"SHA256",digest(source),flush=True)
print("LOCKED_MODULE_IMPORTS",json.dumps(imports,ensure_ascii=False),flush=True)
print("LOCKED_CLASS_INVENTORY",json.dumps(classes,ensure_ascii=False),flush=True)
print("CLASS_SCOPE_ATTRIBUTION_LIMIT","diagnostic start in a class" if any(c["contains_diagnostic_start"] for c in classes) else "module-wide start, not exact class attribution",flush=True)
report={"head":head,"archive_sha256":sha,"entry_sha256":digest(entry),"result":result,"first_error":block,"source":relative,"line":line,"column":col,"file_sha256":digest(source),"imports":imports,"classes":classes}
(OUT/"diagnosis.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")

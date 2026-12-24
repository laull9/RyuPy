"""Original locked NetworkX parent sources: read-only class namespace and direct ancestry facts."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT,OUT=map(lambda p:Path(p).resolve(),sys.argv[1:])
assert sys.version_info[:3]==(3,12,13)
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()=="cf75ad50fbd187e4ee0bf47ab06658dea5974fd1"
assert subprocess.check_output(["git","rev-parse","HEAD^{tree}"],cwd=ROOT,text=True).strip()=="8cd563fb269d1d89882e3eccb45007a6efd999df"
assert not subprocess.check_output(["git","status","--porcelain"],cwd=ROOT,text=True)
assert not OUT.is_relative_to(ROOT)
OUT.mkdir()
sys.path.insert(0,str(ROOT/"tests"))
from fetch_projects import download,extract
from project_gate_contract import load_inputs,audit_sources
digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
[project]=[row for row in load_inputs(ROOT)[1] if row["id"]=="networkx"]
assert (project["pypi"],project["version"],project["deps"],project["entry"])==("networkx","3.3","-","entries/networkx_sample.py")
assert digest(ROOT/"tests/projects"/project["entry"])=="c3f37c255021e8236cbec71132ce2b09bcc2899c7cf18e5f52a91762271eb658"
[lock]=[row.split("\t") for row in (ROOT/"tests/projects/lock.tsv").read_text().splitlines() if row.startswith("networkx\t3.3\t")]
name,version,filename,sha,url=lock
assert filename=="networkx-3.3.tar.gz" and sha=="0c127d8b2f4865f59ae9cb8aafcd60b5c70f3241ebd66f7defad7c4ab90126c9"
assert url.startswith("https://files.pythonhosted.org/")
store=OUT/"store"
(store/"_dist").mkdir(parents=True)
archive=store/"_dist"/filename
assert download(url,archive)==sha
extract(archive,store/"networkx-3.3")
sources,[package_path]=audit_sources(ROOT,store,[project])
assert len(sources["networkx==3.3"]["files"])==878
package=Path(package_path).resolve(strict=True)
print("FROZEN_PARENT_LOCK",sha,len(sources["networkx==3.3"]["files"]),flush=True)
def cls_info(n):
    attrs=[]
    methods=[]
    other=[]
    for stmt in n.body:
        if isinstance(stmt,(ast.Assign,ast.AnnAssign)):
            targets=[ast.unparse(t) for t in stmt.targets] if isinstance(stmt,ast.Assign) else [ast.unparse(stmt.target)]
            attrs.append({"line":stmt.lineno,"targets":targets,"rhs_kind":type(stmt.value).__name__ if stmt.value else None,
                          "rhs":ast.unparse(stmt.value) if stmt.value else None})
        elif isinstance(stmt,(ast.FunctionDef,ast.AsyncFunctionDef)):
            method={"name":stmt.name,"line":stmt.lineno,"decorators":[ast.unparse(d) for d in stmt.decorator_list],
                    "signature":ast.unparse(stmt.args)}
            if stmt.name in ("__set__","__get__","__delete__","__set_name__"):
                method["protocol_body"]=[ast.unparse(s) for s in stmt.body]
            methods.append(method)
        elif isinstance(stmt,ast.Expr) and isinstance(stmt.value,ast.Constant) and isinstance(stmt.value.value,str):
            pass
        else:
            other.append({"kind":type(stmt).__name__,"line":stmt.lineno,"source":ast.unparse(stmt)[:400]})
    return {"name":n.name,"start":n.lineno,"end":n.end_lineno,"bases":[ast.unparse(x) for x in n.bases],
            "decorators":[ast.unparse(x) for x in n.decorator_list],"keywords":[ast.unparse(x) for x in n.keywords],
            "direct_stores":attrs,"methods":methods,"other_direct_statements":other}
report={}
for rel in ("networkx/classes/graph.py","networkx/classes/digraph.py","networkx/classes/multigraph.py","networkx/classes/multidigraph.py"):
    p=package/rel
    assert p.is_file() and p.resolve().is_relative_to(package)
    body=ast.parse(p.read_text(encoding="utf-8"),filename=rel).body
    imports=[{"line":n.lineno,"source":ast.unparse(n)} for n in body if isinstance(n,(ast.Import,ast.ImportFrom))]
    classes=[cls_info(n) for n in body if isinstance(n,ast.ClassDef)]
    report[rel]={"sha256":digest(p),"imports":imports,"classes":classes}
    print("ACTUAL_LOCKED_PARENT",rel,digest(p),flush=True)
    print("ACTUAL_PARENT_IMPORTS",json.dumps(imports,ensure_ascii=False),flush=True)
    for cl in classes:
        print("ACTUAL_CLASS_NAMESPACE",json.dumps(cl,ensure_ascii=False),flush=True)
assert audit_sources(ROOT,store,[project])[0]==sources
assert not subprocess.check_output(["git","status","--porcelain"],cwd=ROOT,text=True)
(OUT/"parents.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
print("SOURCE_ONLY_NO_COMPILER_OR_EXECUTION",flush=True)

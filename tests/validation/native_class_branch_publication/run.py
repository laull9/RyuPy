"""Legacy publication mechanism, isolated HIR overlay. No production changes."""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path
from types import SimpleNamespace
REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
PATH="crates/ryupy-hir/src/module_definition_bindings.rs"
BEFORE="316aa89992634e8334a288666517acff948a4c7caafa24ee9ec658131c5b1a44"
AFTER="bf476155e824ec5549278ff03fe55d7f2731522ea1b4092b87c80982a7992c15"
RUST=r'''
// 模块级 if 定义函数预留了公开槽；不能让未执行的后续 def 遮蔽已完成的普通类。
// 只承认一个直属无基类和一个更晚的同名 if 内直接普通 def，不计算条件的真假。
fn class_before_branch_def(body: &[ast::Stmt]) -> Vec<Name> {
    let mut count = FxHashMap::<Name, usize>::default();
    for key in crate::closures_find::collect_def_names(body) {
        *count.entry(key).or_default() += 1;
    }
    let mut roots = FxHashSet::<Name>::default();
    let mut result = Vec::new();
    for stmt in body {
        match stmt {
            ast::Stmt::ClassDef(c) if c.decorator_list.is_empty()
                && c.type_params.is_none()
                && c.arguments.as_ref().is_none_or(|a| a.args.is_empty() && a.keywords.is_empty()) =>
            {
                let key = Name::from(c.name.as_str());
                if count.get(&key) == Some(&2)
                    && !key.as_str().starts_with("__")
                    && crate::scope::resolve_builtin(key.as_str()).is_none()
                    && !crate::unresolved_globals::unsupported_builtin(key.as_str())
                {
                    roots.insert(key);
                }
            }
            ast::Stmt::If(branch) if branch.elif_else_clauses.is_empty() => {
                for s in &branch.body {
                    let ast::Stmt::FunctionDef(f) = s else { continue; };
                    let key = Name::from(f.name.as_str());
                    if roots.contains(&key) && f.decorator_list.is_empty() && !f.is_async
                        && f.type_params.is_none() && !crate::generator_scan::contains_yield(&f.body)
                    {
                        result.push(key);
                    }
                }
            }
            _ => {}
        }
    }
    result
}

#[cfg(test)]
#[test]
fn branch_def_public_slot_scope() {
    let should_select = |source: &str| {
        let mut db = ryupy_base::SourceDb::default();
        let file = db.add("slot_owner.py", source);
        let (parsed, diagnostics) = ryupy_syntax::parse(file, source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let selected = class_before_branch_def(&parsed.module.body);
        if selected.is_empty() { return false; }
        assert_eq!(selected.len(), 1);
        let (module, diagnostics) = crate::lower_module(&parsed, &crate::ModuleInfo::default(), source);
        assert!(diagnostics.is_empty(), "{diagnostics:?}");
        let class = &module.classes[module.top_classes[0]];
        let slot = class.decorated_binding.expect("公开绑定");
        assert_eq!(module.vars.iter().filter(|(_, v)| v.name == selected[0]).count(), 1);
        assert!(module.vars[slot].is_global && module.vars[slot].name == selected[0]);
        true
    };
    let tail = "\nif switch:\n    def Route(): return 0\n";
    assert!(should_select("switch=False\nclass Route: pass\nif switch:\n    def Route(): return 0\n"));
    for head in ["class Route: pass\nclass Route: pass", "@wrap\nclass Route: pass",
        "class Route(metaclass=Meta): pass", "class Route(B): pass",
        "if switch:\n    class Route: pass", "def Route(): pass"] {
        assert!(!should_select(&format!("{head}{tail}")));
    }
    for extra in ["@wrap\n    def Route(): pass", "async def Route(): pass", "def Route(): yield 1",
        "def Route(): pass\n    def Route(): pass", "def other(): pass"] {
        assert!(!should_select(&format!("class Route: pass\nif switch:\n    {extra}\n")));
    }
    assert!(!should_select(&format!("{tail}class Route: pass\n")));
}
'''
CASES={"plain":{"entry":"from origin import *\nimport origin\nfrom origin import _Kind as named\nprint(\"access\", _Kind is named, _Kind is origin._Kind, _Kind is origin.read())\nprint(\"class\", _Kind.marker, _Kind().owner() is _Kind)\n","origin":"__all__ = [\"_Kind\"]\nseed = 7\nimport cycle\nclass _Kind:\n    marker = cycle.touch()\n    def owner(self):\n        return __class__\ndef read():\n    return _Kind\nprint(\"complete\")\n","cycle":"import origin\nfrom origin import seed\nprint(\"early\", seed, hasattr(origin, \"_Kind\"))\ndef touch():\n    print(\"building\")\n    return 12\ndef switch():\n    print(\"branch\")\n    return False\n"},"dead":{"entry":"from origin import *\nimport origin\nfrom origin import _Kind as named\nprint(\"access\", _Kind is named, _Kind is origin._Kind, _Kind is origin.read())\nprint(\"class\", _Kind.marker, _Kind().owner() is _Kind)\n","origin":"__all__ = [\"_Kind\"]\nseed = 7\nimport cycle\nclass _Kind:\n    marker = cycle.touch()\n    def owner(self):\n        return __class__\ndef read():\n    return _Kind\nif cycle.switch():\n    def _Kind():\n        return 73\nprint(\"complete\")\n","cycle":"import origin\nfrom origin import seed\nprint(\"early\", seed, hasattr(origin, \"_Kind\"))\ndef touch():\n    print(\"building\", hasattr(origin, \"_Kind\"))\n    return 12\ndef switch():\n    print(\"branch\")\n    return False\n"},"live":{"entry":"from origin import *\nimport origin\nfrom origin import _Kind as named\nprint(\"access\", _Kind is named, _Kind is origin._Kind, _Kind is origin.read())\nprint(\"replacement\", _Kind(), origin.saved.marker, origin.saved().owner() is origin.saved)\n","origin":"__all__ = [\"_Kind\"]\nseed = 7\nimport cycle\nclass _Kind:\n    marker = cycle.touch()\n    def owner(self):\n        return __class__\ndef read():\n    return _Kind\nsaved = _Kind\nif cycle.switch():\n    def _Kind():\n        return 73\nprint(\"complete\")\n","cycle":"import origin\nfrom origin import seed\nprint(\"early\", seed, hasattr(origin, \"_Kind\"))\ndef touch():\n    print(\"building\", hasattr(origin, \"_Kind\"))\n    return 12\ndef switch():\n    print(\"branch\")\n    return True\n"},"retry":{"entry":"import observer\ntry:\n    import fragile\nexcept ValueError:\n    print(\"old after failure\", observer.seen[0]._Kind)\nimport fragile\nfrom fragile import _Kind\nprint(\"retry\", len(observer.seen), fragile is observer.seen[1], fragile is observer.seen[0], _Kind.marker, _Kind().owner() is _Kind)\n","observer":"seen = []\ndef touch():\n    import fragile\n    from fragile import _Kind\n    seen.append(fragile)\n    print(\"before\", _Kind, fragile._Kind)\n    if len(seen) == 1:\n        raise ValueError(\"body\")\n    return 16\n","fragile":"import observer\n_Kind = \"retained\"\nclass _Kind:\n    marker = observer.touch()\n    def owner(self):\n        return __class__\nif len(observer.seen) == 9:\n    def _Kind():\n        return 17\n"},"decorated":{"entry":"from origin import *\nprint(\"wrapped\", _Kind)\n","origin":"__all__ = [\"_Kind\"]\ndef wrap(cls):\n    print(\"decorate\")\n    return 31\n@wrap\nclass _Kind:\n    pass\nif False:\n    def _Kind():\n        return 73\n"},"duplicate":{"entry":"class Route: pass\nclass Route: pass\nif False:\n    def Route(): return 2\n"},"meta":{"entry":"class Route(metaclass=type): pass\nif False:\n    def Route(): return 2\n"},"simple":{"entry":"import routes\nprint(\"get\", hasattr(routes, \"_Route\"))\n","routes":"events = []\ndef build():\n    events.append(\"body\")\n    return 1\nclass _Route:\n    marker = build()\n    @property\n    def __doc__(self):\n        return \"doc\"\n    @__doc__.setter\n    def __doc__(self, value):\n        self.value = value\nif len(events) == 9:\n    def _Route():\n        return 2\nprint(\"end\", events)\n"}}
# Keep the eight original inputs verbatim. Four separate controls exercise the same publication
# stages without claiming a class cell. They also assert the actual instance type after rebinding.
CASES.update({"ordinary":{"entry":"from origin import *\nimport origin\nfrom origin import _Kind as named\nprint(\"access\", _Kind is named, _Kind is origin._Kind, _Kind is origin.read())\nprint(\"class\", _Kind.marker, _Kind().read_marker(), type(_Kind()) is _Kind)\n","origin":"__all__ = [\"_Kind\"]\nseed = 7\nimport cycle\nclass _Kind:\n    marker = cycle.touch()\n    def read_marker(self):\n        return self.marker\ndef read():\n    return _Kind\nprint(\"complete\")\n","cycle":"import origin\nfrom origin import seed\nprint(\"early\", seed, hasattr(origin, \"_Kind\"))\ndef touch():\n    print(\"building\")\n    return 12\ndef switch():\n    print(\"branch\")\n    return False\n"},"stays":{"entry":"from origin import *\nimport origin\nfrom origin import _Kind as named\nprint(\"access\", _Kind is named, _Kind is origin._Kind, _Kind is origin.read())\nprint(\"class\", _Kind.marker, _Kind().read_marker(), type(_Kind()) is _Kind)\n","origin":"__all__ = [\"_Kind\"]\nseed = 7\nimport cycle\nclass _Kind:\n    marker = cycle.touch()\n    def read_marker(self):\n        return self.marker\ndef read():\n    return _Kind\nif cycle.switch():\n    def _Kind():\n        return 73\nprint(\"complete\")\n","cycle":"import origin\nfrom origin import seed\nprint(\"early\", seed, hasattr(origin, \"_Kind\"))\ndef touch():\n    print(\"building\", hasattr(origin, \"_Kind\"))\n    return 12\ndef switch():\n    print(\"branch\")\n    return False\n"},"swap":{"entry":"from origin import *\nimport origin\nfrom origin import _Kind as named\nprint(\"access\", _Kind is named, _Kind is origin._Kind, _Kind is origin.read())\nprint(\"replacement\", _Kind(), origin.saved.marker, origin.saved().read_marker(), type(origin.saved()) is origin.saved)\n","origin":"__all__ = [\"_Kind\"]\nseed = 7\nimport cycle\nclass _Kind:\n    marker = cycle.touch()\n    def read_marker(self):\n        return self.marker\ndef read():\n    return _Kind\nsaved = _Kind\nif cycle.switch():\n    def _Kind():\n        return 73\nprint(\"complete\")\n","cycle":"import origin\nfrom origin import seed\nprint(\"early\", seed, hasattr(origin, \"_Kind\"))\ndef touch():\n    print(\"building\", hasattr(origin, \"_Kind\"))\n    return 12\ndef switch():\n    print(\"branch\")\n    return True\n"},"restart":{"entry":"import observer\ntry:\n    import fragile\nexcept ValueError:\n    print(\"old after failure\", observer.seen[0]._Kind)\nimport fragile\nfrom fragile import _Kind\nprint(\"retry\", len(observer.seen), fragile is observer.seen[1], fragile is observer.seen[0], _Kind.marker, _Kind().read_marker(), type(_Kind()) is _Kind)\n","observer":"seen = []\ndef touch():\n    import fragile\n    from fragile import _Kind\n    seen.append(fragile)\n    print(\"before\", _Kind, fragile._Kind)\n    if len(seen) == 1:\n        raise ValueError(\"body\")\n    return 16\n","fragile":"import observer\n_Kind = \"retained\"\nclass _Kind:\n    marker = observer.touch()\n    def read_marker(self):\n        return self.marker\nif len(observer.seen) == 9:\n    def _Kind():\n        return 17\n"}})
CONTROL_RED="9e68f6f6b6a6c487ac3b0c4e4cb87f625558bcc8e6864cda9114abdad5a7dfcd"
def digest(data):
    return hashlib.sha256(data).hexdigest()

def sha(p):
    with Path(p).open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()

def check_source(table):
    for name,d in table.items():
        assert not Path(name).is_symlink() and sha(name)==d,name

def save():
    (OUT/"summary.json").write_text(json.dumps(report,indent=2))
    print(report["stage"],report["status"],flush=True)


def apply():
    p=Path(PATH)
    assert not p.is_symlink() and sha(p)==BEFORE
    old=p.read_text()
    key="for name in rebound_roots(&parsed.module.body) {"
    assert old.count(key)==1
    p.write_text(old.replace(key,"for name in rebound_roots(&parsed.module.body).into_iter()\n            .chain(class_before_branch_def(&parsed.module.body))\n        {")+RUST)
    assert sha(p)==AFTER
def oracle():
    for case,files in CASES.items():
        folder=OUT/case
        folder.mkdir()
        for name,data in files.items():
            (folder/(name+".source")).write_text(data)
        with tempfile.TemporaryDirectory() as work:
            w=Path(work)
            for name,data in files.items():(w/(name+".py")).write_text(data)
            for tag,python,version in [("cp12",sys.executable,"3.12.13"),("cp13",os.environ["CP13"],"3.13.5")]:
                assert subprocess.check_output([python,"-ISB","-c","import sys; print(sys.implementation.name, sys.version.split()[0])"],text=True).strip()=="cpython "+version
                p=subprocess.run([python,"-ISB","-c","import sys,runpy; sys.path.insert(0,sys.argv[1]); runpy.run_path('entry.py',run_name='__main__')",w],cwd=w,capture_output=True,timeout=60)
                (folder/(tag+".stdout")).write_bytes(p.stdout)
                (folder/(tag+".stderr")).write_bytes(p.stderr)
                assert p.returncode==0 and not p.stderr and p.stdout==(folder/"cp12.stdout").read_bytes(),(case,p.stdout,p.stderr)
            print(case,p.stdout)

def bundle(arm):
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    assert target.exists()==(arm=='trial')
    cargo=["cargo","build","--locked","-p","ryupy-cli","--target-dir",str(target),"--message-format=json-render-diagnostics"]
    report["cargo"]=cargo
    save()
    log=OUT/(arm+"-cargo.jsonl")
    with log.open("wb") as stream:
        subprocess.run(cargo,stdout=stream,check=True,timeout=1800)
    rows=[json.loads(x) for x in log.read_text().splitlines()]
    assert rows[-1]["reason"]=="build-finished" and rows[-1]["success"]
    [clirow]=[r for r in rows if r.get("executable") and r["target"]["name"]=="ryupy"]
    cli=Path(clirow["executable"]).resolve(strict=True)
    assert cli==target/"debug/ryupy"
    [driver]=[r for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]=="ryupy_driver"]
    for key,row in [("cli",clirow),("driver",driver)]:
        report[key+"_features"]=row["features"]
        assert row["features"]==[],row["features"]
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/(arm+"-"+payload.name))
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"PyModules\x00" in blob and b"ImportStar\x00" in blob
    assert blob in cli.read_bytes()
    report.update(runtime_sha256=digest(blob),runtime_payload_sha256=sha(payload),cli_sha256=sha(cli),cargo_log_sha256=sha(log))
    assert git("rev-parse","HEAD")==REV and git("status","--porcelain")==("M "+PATH if arm=="trial" else "")
    report[arm]={k:report[k] for k in ("cli_sha256","runtime_sha256","runtime_payload_sha256","cargo_log_sha256","cli_features","driver_features")}
    if arm=="trial":
        assert report["runtime_sha256"]==report["old"]["runtime_sha256"]
        assert report["cli_sha256"]!=report["old"]["cli_sha256"]
    
    save()

def ilc_witness(build,log,main,evidence,source_sha):
    [pe]=[Path(line.partition("：")[2]) for line in log.splitlines() if line.startswith("CIL 中间产物：")]
    assert pe.name==main.stem+".dll" and pe.resolve(strict=True).is_relative_to(build)
    staged=pe.parent/"RyuPy.Runtime.dll"
    assert digest(staged.read_bytes())==report["runtime_sha256"]
    [rsp]=[p for p in build.rglob("*.ilc.rsp") if p.name.startswith("RyuPyAotHost_")]
    [host]=[p for p in rsp.parents if p.is_relative_to(build) and (p/"Host.csproj").is_file()]
    assert subprocess.check_output(["dotnet","--version"],cwd=host,text=True,env=env).strip()=="10.0.403"
    if (host/"sdk.version").exists():
        assert (host/"sdk.version").read_text(encoding="utf-8-sig").strip()=="10.0.403"
    shutil.copyfile(rsp,evidence/"actual.ilc.rsp")
    inputs={}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg=line.strip()
        if not arg.startswith("-r:"):
            continue
        item=Path(arg[3:].strip('"'))
        if item.name not in (pe.name,staged.name):
            continue
        assert item.name not in inputs
        actual=host/item
        assert actual.is_file() and not actual.is_symlink()
        sha=digest(actual.read_bytes())
        assert sha==digest((pe.parent/item.name).read_bytes())
        inputs[item.name]={"ref":str(actual),"sha256":sha}
    assert set(inputs)=={pe.name,staged.name}
    witness=dict(inputs=inputs,rsp_sha256=digest(rsp.read_bytes()),managed=digest(pe.read_bytes()),
                 runtime=report["runtime_sha256"],source_sha256=source_sha)
    (evidence/"ilc.json").write_text(json.dumps(witness,indent=2))
    return witness


def measure(arm,name,mode):
    folder=OUT/(arm+"-"+mode+"-"+name)
    folder.mkdir()
    row=report["runs"][folder.name]={"status":"preparing"}
    with tempfile.TemporaryDirectory(prefix="移动 Publication ") as moved:
        dest=Path(moved)/"published"
        empty=Path(moved)/"empty"
        empty.mkdir()
        with tempfile.TemporaryDirectory(prefix="build-") as td:
            w=Path(td)
            for leaf,source in CASES[name].items():
                f=w/(leaf+".py")
                f.write_text(source)
                assert sha(f)==sha(OUT/name/(leaf+".source"))
            main=w/"entry.py"
            build=w/"out"
            argv=[cli,"--native","build",main,"-o",build]
            if mode=="onefile":argv.append("--onefile")
            p=run_process(argv,w,env,folder/"build",1200,folder,check=False)
            raw,err=streams(folder,"build")
            assert sha(cli)==report["cli_sha256"]
            row.update(exit_build=p["exit"],diagnostic=err[-1400:].decode(errors="replace"))
            save()
            if name in ("duplicate","meta"):
                reason=b"E0102" if name=="duplicate" else b"E0100"
                assert not p["failure"] and p["exit"]!=0 and reason in raw+err,(name,err[-900:])
                assert not list(build.rglob("entry"))
                row["status"]="build-rejected"
                return
            assert not p["failure"] and p["exit"]==0,err[-1000:]
            if mode=="jit":
                layout=built_product(err,build,"entry","jit")
                exe=layout.entry
                assert sha(layout.data/"RyuPy.Runtime.dll")==report["runtime_sha256"]
                pe=layout.data/"entry.dll"
            else:
                row["ilc"]=ilc_witness(build,err.decode(),main,folder,sha(main))
                pe=Path(row["ilc"]["inputs"]["entry.dll"]["ref"])
                exe=verified_native(build,SimpleNamespace(name="entry"),err,mode="onefile")
                assert list(exe.parent.iterdir())==[exe]
                dist=build/"entry.dist"
                assert dist.is_dir() and not any(p.suffix.lower() in (".py",".pyc") or "python" in p.name.lower() for p in dist.rglob("*"))
            row.update(managed=sha(pe),image=sha(exe),runtime=report["runtime_sha256"])
            save()
            assert exe.name=="entry" and not exe.is_symlink()
            shutil.move(exe.parent,dest)
        assert not w.exists() and not main.exists() and not build.exists()
        for file in dest.rglob("*"):
            assert not file.is_symlink() and file.suffix.lower() not in (".py",".pyc") and "python" not in file.name.lower(),file
        target=dest/"entry"
        assert target.read_bytes()[:4]==b"\x7fELF" and sha(target)==row["image"]
        if mode=="jit":
            assert sha(dest/"internal/RyuPy.Runtime.dll")==row["runtime"]
            assert sha(dest/"internal/entry.dll")==row["managed"]
        clean={"HOME":str(empty),"TMPDIR":str(empty),"PATH":"","LC_ALL":"C.UTF-8","PYTHONHOME":"/absent","PYTHONPATH":"/absent"}
        if mode=="jit":clean["DOTNET_ROOT"]=os.environ["DOTNET_ROOT"]
        proc=run_process([target],empty,clean,folder/"native",90,folder,check=False)
        out,err=streams(folder,"native")
        row.update(relocated=True,exit=proc["exit"],stdout=digest(out),stderr=digest(err),error=err.decode(errors="replace")[:1200])
        save()
        assert not proc["failure"] and sha(target)==row["image"]
        expected=(OUT/name/"cp12.stdout").read_bytes()
        if arm=="old" and name in ("dead","stays"):
            assert proc["exit"]==1 and out==b"early 7 False\nbuilding False\nbranch\ncomplete\n" and err.splitlines()[-1]==b"AttributeError: module 'origin' has no attribute '_Kind'",(out,err)
            status="completed-then-star-missing"
        elif arm=="old" and name=="simple":
            assert proc["exit"]==0 and out==b"end ['body']\nget False\n" and not err,(out,err)
            status="completed-then-getter-missing"
        elif arm=="old" and name in ("retry","restart"):
            assert proc["exit"]==1 and out==expected[:expected.index(b"retry 2 ")] and err.splitlines()[-1]==b"AttributeError: 'str' object has no attribute 'marker'",(out,err)
            status="old-retry-still-string"
        elif name in ("plain","dead","live","retry"):
            prefix=expected[:expected.rfind(b"\n",0,-1)+1]
            if arm=="old" and name=="live":
                prefix=prefix.replace(b"access True True True",b"access True True False")
            assert proc["exit"]==1 and out==prefix and err.splitlines()[-1]==b"NameError: name '__class__' is not defined",(out,err)
            status="known-legacy-cell-mismatch"
        elif arm=="old" and name=="swap":
            assert proc["exit"]==0 and not err and out==expected.replace(b"access True True True",b"access True True False"),(out,err)
            status="old-reader-stale"
        else:
            assert proc["exit"]==0 and not err and out==expected,(out,err)
            status="matched"
        loaded=run_process([target],empty,{**clean,"LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(empty/"loader")},
                           folder/"loaded",90,folder,check=False)
        raw=b"".join(p.read_bytes() for p in empty.glob("loader.*"))
        (folder/"loader.log").write_bytes(raw)
        assert not loaded["failure"] and loaded["exit"]==proc["exit"] and streams(folder,"loaded")== (out,err)
        assert b"transferring control:" in raw and b"libc.so" in raw
        assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
        assert sha(target)==row["image"] and not list(empty.rglob("*.pyc"))
        row["status"]=status
    save()
def run():
    global env
    assert not OUT.is_relative_to(ROOT) and "RYUPY_RUNTIME_DIR" not in os.environ
    assert git("rev-parse","HEAD")==REV and not git("status","--porcelain")
    report.update(tree=git("rev-parse","HEAD^{tree}"),gate=sha(__file__),carrier=os.environ["GITHUB_SHA"])
    for name in ("cargo","rustc","dotnet","uv"):
        tool=Path(shutil.which(name)).resolve(strict=True)
        report["tools"][name]=dict(sha256=sha(tool),version=subprocess.check_output([name,"--version"],text=True).strip())
    assert report["tools"]["dotnet"]["version"]=="10.0.403"
    assert report["tools"]["rustc"]["version"].startswith("rustc 1.99.1 ")
    assert report["tools"]["uv"]["version"].startswith("uv 0.13.4")
    report["stage"]="dual-cpython"
    save()
    oracle()
    env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT","MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    report["stage"]="cargo+embedded"
    rejected=[]
    for arm in ("old","trial"):
        report["stage"]=arm+"-build"
        save()
        if arm=="trial":
            apply()
            (OUT/"hir.diff").write_bytes(subprocess.check_output(["git","diff","--no-ext-diff"]))
            with (OUT/"scope-test.log").open("wb") as f:
                result=subprocess.run(["cargo","test","--locked","-p","ryupy-hir","--lib","branch_def_public_slot_scope"],
                                     stdout=f,stderr=subprocess.STDOUT,timeout=1200)
            test=(OUT/"scope-test.log").read_bytes()
            if result.returncode or b"1 passed; 0 failed" not in test:
                print(test[-2500:].decode(errors="replace"))
                raise AssertionError("scope test")
        bundle(arm)
        for mode,names in [("jit",tuple(CASES)),("onefile",("plain","dead","simple","stays","swap","restart") if arm=="old" else ("plain","dead","simple","live","retry","decorated","ordinary","stays","swap","restart"))]:
            if mode=="onefile" and any(k.startswith(arm+"-jit-") for k in rejected):
                continue
            for name in names:
                key=arm+"-"+mode+"-"+name
                report["stage"]=key
                save()
                try: measure(arm,name,mode)
                except Exception:
                    traceback.print_exc()
                    report["runs"].setdefault(key,{}).update(status="unverified",failure=traceback.format_exc()[-1200:])
                    rejected.append(key)
                save()
    assert sha(PATH)==AFTER and git("status","--porcelain")=="M "+PATH
    assert not rejected,rejected
    report.update(stage="done",status="publication-only-legacy-cell-still-fails")

if __name__=="__main__":
    assert __debug__ and sys.version_info[:3]==(3,12,13)
    ROOT=Path.cwd()
    OUT=Path(sys.argv[1]).resolve()
    OUT.mkdir()
    sys.path.insert(0,str(ROOT/"tests"))
    sys.path.insert(0,str(ROOT/"tests/cpython"))
    from run_projects_onefile import run_process,streams,verified_native,host_rid
    from support import built_product
    assert host_rid()=="linux-x64"
    report=dict(base=REV,prior_red_zip=CONTROL_RED,classcell_qualified=False,status="pending",stage="initial",tools={},runs={},full_rebinding=False,networkx_business=False)
    try:
        run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-1800:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Module class publication:",report["stage"],report["status"],file=md)
            print("Legacy __class__ still fails. Scratch HIR only, same embedded runtime. No package result or general namespace claim.",file=md)
            for k,v in report["runs"].items(): print("*",k,v.get("status"),file=md)

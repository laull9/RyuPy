"""真实导入模块中词法嵌套 slots 的独立限定试验。不修改默认产品。"""
import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path
from types import SimpleNamespace

REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
FEATURE="native-lexical-slots"
OLD="native-declared-slots"
FLAG="RYUPY_TEST_LEXICAL_SLOTS"
WATCH="RYUPY_TEST_CIL_ENTRIES"
BEFORE,AFTER=[{"crates/ryupy-cli/Cargo.toml":"647fe7beeabe97f6a9389943b4ff6959b16890d75d725da116585ff4d36e105f","crates/ryupy-driver/Cargo.toml":"be78a0ed8d720d38f83c055352904447c8f24be000ea4216f945af42be5d6074","crates/ryupy-driver/runtime_bundle_build.rs":"c40cb749f3dbb9af95be17bd66e65acdfb7a3e929f8cb10e5c78202334ddf126","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"886c5afb7490c9d422a105c13165747f01a9253260064d7b9b490bd379430b18","crates/ryupy-hir/Cargo.toml":"824675630c1c8a3a2fb2a2db5a0999546e48934e7473a2694194b7bca20dac24","crates/ryupy-hir/src/lib.rs":"a9a76571789c9cf4067e93b1d7ff564c7e71ba9bf3e335a68907ff8ed32555ae","crates/ryupy-hir/src/linked_diamond.rs":"d3fc254388633f81ec53a8be53d8c6fdf0f5bbdfa6f11d44d3212db171e12936","crates/ryupy-driver/src/linked_diamond.rs":"aa16c5dcd46c0306cfeb2dedf5472abc87205a46f17e47998b9f4536718927d9","runtime/RyuPy.Runtime/PyLexicalClassFactory.cs":"b66903ee32793a33b13104d1b63fe44fde58620a7cb79f988fa442baa48a5dcd"},{"crates/ryupy-cli/Cargo.toml":"00f34bc523a732307abd775c9dcc0f70df5ded083a3314edc0145253ead357af","crates/ryupy-driver/Cargo.toml":"3c3d84e2811e92d098cf5cbeadfb730445cb6f035edc19a7165cb307a290d1fd","crates/ryupy-driver/runtime_bundle_build.rs":"31ddc9154dc3496c596dbc026895cf509a29b5850a30721c0ba0e3973f23a4df","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"eec2b8a401740b1d5a333bdd2ebe2393949a9a0412cefc79cb4f7165fec553f7","crates/ryupy-hir/Cargo.toml":"a137e2cce5df485eef77a3516ebeb412fdc9396758d878389a405001f7d3025a","crates/ryupy-hir/src/lib.rs":"aed83e55f2207eaa55fd595bb62d4f415664d3d1f4797c84c9f8e948309dce70","crates/ryupy-hir/src/linked_diamond.rs":"f02cb34395bc0895ff695b73c7402a2c40c68215943fa896d32dd5d54eb92052","crates/ryupy-driver/src/linked_diamond.rs":"28a77e5c62e7cdcabe13223e4fedb35605e7d32b05a10559b19ea6925bddc114","runtime/RyuPy.Runtime/PyLexicalClassFactory.cs":"bd07283f550e8d5ef1c3e253863d2821072a1c59da1ff1a785dab25f63a9d2f7","runtime/RyuPy.Runtime/PyNestedSlotProof.cs":"0c856c4bc902cdbb1cccbc7509f8eb8b91eb9732af632d26036b9959e035614d"}]
SOURCE={"entry":"class Anchor:\n    __slots__ = (\"z\",)\na = Anchor()\na.z = 8\nprint(\"direct\", a.z, hasattr(a, \"__dict__\"))\nclass Base:\n    class Item:\n        __slots__ = (\"key\", \"value\")\n        def __init__(self, key, value):\n            self.key = key\n            self.value = value\n        def owner(self):\n            return __class__\nclass Derived(Base):\n    class Node(Base.Item):\n        __slots__ = (\"left\", \"next\", \"prev\", \"parent\")\n        def __init__(self, key, value):\n            super().__init__(key, value)\n            self.left = None\n            self.next = None\n            self.prev = None\n            self.parent = None\n        def current(self):\n            return __class__\nclass Another:\n    class Item:\n        __slots__ = (\"other\",)\nx = Base.Item(\"a\", 4)\ny = Derived.Node(\"b\", 7)\nz = Another.Item()\nz.other = 11\nprint(Base.Item.__qualname__, Derived.Node.__qualname__, Another.Item.__qualname__)\nprint(Base.Item.__slots__, Derived.Node.__slots__)\nprint(x.key, x.value, y.key, y.value, z.other)\nprint(x.owner() is Base.Item, y.owner() is Base.Item, y.current() is Derived.Node)\nprint(isinstance(y, Base.Item), isinstance(y, Another.Item), hasattr(y, \"__dict__\"), hasattr(x, \"__dict__\"))\ny.parent = x\nprint(y.parent is x, y.left is None, y.next is None, y.prev is None)\ntry:\n    y.unlisted = 4\nexcept AttributeError:\n    print(\"no extras\")\ntry:\n    x.__dict__ = {}\nexcept AttributeError:\n    print(\"no dictionary\")\ndel y.key\ntry:\n    print(y.key)\nexcept AttributeError:\n    print(\"unset\")\ny.key = \"new\"\nprint(x.key, y.key)\nsaved = Derived.Node\nDerived.Node = Another.Item\nprint(y.current() is saved, Derived.Node is Another.Item, y.owner() is Base.Item)\n","conflict":"class Holder:\n    class Row:\n        __slots__ = (\"value\",)\n        def value(self):\n            return 1\n","duplicate":"class Holder:\n    class Row:\n        __slots__ = (\"x\", \"x\")\nprint(Holder.Row.__slots__)\n","dict":"class Holder:\n    class Row:\n        __slots__ = (\"__dict__\",)\nprint(hasattr(Holder.Row(), \"__dict__\"))\n","weak":"class Holder:\n    class Row:\n        __slots__ = (\"__weakref__\",)\nprint(hasattr(Holder.Row(), \"__weakref__\"))\n","shadow":"class Root:\n    class Row:\n        __slots__ = (\"x\",)\nclass Child(Root):\n    class Leaf(Root.Row):\n        __slots__ = (\"x\",)\nprint(Child.Leaf.__slots__)\n","tamper":"class Root:\n    class Row:\n        __slots__ = (\"x\",)\nclass Other:\n    class Row:\n        __slots__ = (\"x\",)\nRoot.Row = Other.Row\nclass Child(Root):\n    class Leaf(Root.Row):\n        __slots__ = (\"y\",)\nprint(isinstance(Child.Leaf(), Other.Row))\n","dynamic":"names = (\"key\",)\nclass Holder:\n    class Row:\n        __slots__ = names\nprint(Holder.Row.__slots__)\n"}
EXPECTED={"entry":"direct 8 False\nBase.Item Derived.Node Another.Item\n('key', 'value') ('left', 'next', 'prev', 'parent')\na 4 b 7 11\nTrue True True\nTrue False False False\nTrue True True True\nno extras\nno dictionary\nunset\na new\nTrue True True\n","conflict":"","duplicate":"('x', 'x')\n","dict":"True\n","weak":"True\n","shadow":"('x',)\n","tamper":"True\n","dynamic":"('key',)\n"}
GUARD="NotImplementedError: lexical class factory does not support class protocol __slots__"
BAD="NotImplementedError: unsupported declared slot declaration"
CONFLICT="ValueError: 'value' in __slots__ conflicts with class variable"
ERRORS=dict(conflict=CONFLICT,duplicate=BAD,dict=BAD,weak=BAD,
    shadow="NotImplementedError: shadowing inherited storage is not supported",
    tamper="NotImplementedError: lexical class factory does not support nested slot base identity",dynamic=GUARD)
LAYOUT=r'''// 仅编译器 LexicalClassPrepare 的不可写证明可创建；运行期保留真实限定名、基引用与声明元组。
#if NATIVE_LEXICAL_SLOTS
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public static partial class PyLexicalClassFactory
{
    private sealed record NestedSlotPlan(ModuleExecutionSource Owner, string Qual, string BaseKey, string[] Fields);

    private static object PrepareNested(string name, string proof, object? module, object?[] bases)
    {
        string[] pieces = proof.Split(':');
        if (pieces.Length != 4 || pieces[0] != "@nested-slots" || pieces[1].Split('.') is not [_, var leaf]
            || leaf != name || pieces[3].Length == 0 || bases.Length != (pieces[2].Length == 0 ? 0 : 1))
            throw Unsupported("malformed nested slot proof");
        string qual = pieces[1];
        if (Environment.GetEnvironmentVariable("RYUPY_TEST_LEXICAL_SLOTS") != "1")
            return PrepareLexicalForMode(name, qual, module, bases, System.Runtime.CompilerServices.RuntimeFeature.IsDynamicCodeSupported);
        if (PyProvider.Current is not null ||
            PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource { Source.IsInstance: false } owner)
            throw Unsupported("nested slot origin");
        var plan = new NestedSlotPlan(owner, qual, pieces[2], pieces[3].Split(','));
        if (bases.Length != 0 && bases[0] is not PyClass)
            throw Unsupported("nested slot base identity");
        CheckNested(plan, bases.Length == 0 ? null : (PyClass?)bases[0]);
        var frame = (Frame)PrepareLexicalForMode(name, qual, module, bases, System.Runtime.CompilerServices.RuntimeFeature.IsDynamicCodeSupported);
        frame.NestedSlots = plan;
        return frame;
    }

    private static void CheckNested(NestedSlotPlan plan, PyClass? parent)
    {
        if (PyProvider.Current is not null || !ReferenceEquals(PyTraceback.CallerSource(1).Origin, plan.Owner)
            || plan.Owner.NativeSlotBases?.ContainsKey("@nested:" + plan.Qual) == true)
            throw Unsupported("nested slot origin");
        if (plan.BaseKey.Length == 0 && parent is null) return;
        if (plan.BaseKey.Length == 0 || parent is null || plan.Owner.NativeSlotBases is not { } members
            || !members.TryGetValue("@nested:" + plan.BaseKey, out PyClass? original)
            || !ReferenceEquals(original, parent) || !parent.IsCompletedOrdinaryLexicalBase
            || parent.HasMultipleInheritance || parent.HasForeignHierarchy || !parent.HasSlotLayout
            || parent.HasInstanceDictionary || !parent.IsLexicalFactoryFamily)
            throw Unsupported("nested slot base identity");
        ValidateAncestors(parent);
    }

    private static PyClass FinishNested(Frame frame, NestedSlotPlan plan)
    {
        CheckNested(plan, frame.Parent);
        if (frame.Bases is not null || frame.ForeignBase is not null
            || !frame.Namespace.TryGetValue("__qualname__", out var label) || label is not string q || q != plan.Qual
            || !frame.Namespace.TryGetValue("__slots__", out var raw) || raw is not PyTuple tuple
            || raw.GetType() != typeof(PyTuple) || tuple.Items.Length != plan.Fields.Length)
            throw Unsupported("nested slot declaration mismatch");
        for (int i = 0; i < tuple.Items.Length; ++i)
            if (tuple.Items[i] is not string field || field != plan.Fields[i])
                throw Unsupported("nested slot declaration mismatch");
        var rest = new Dictionary<string,object?>(frame.Namespace, StringComparer.Ordinal);
        rest.Remove("__slots__");
        ValidateNamespace(rest, allowCached: false, allowSetter: false);
        var result = new PyClass(frame.Name) { BaseClass = frame.Parent };
        foreach (var pair in frame.Namespace) result.Attributes[pair.Key] = pair.Value;
        result.StageNativeBase(plan.Owner, "@nested:" + plan.Qual,
            frame.Parent is null ? Array.Empty<object?>() : new object?[] { frame.Parent }, declaredSlots: true);
        try
        {
            result.FinalizeOrdinaryConstruction();
            result.EnableLexicalFactoryFamily();
            result.CommitNativeBase();
            return result;
        }
        catch { result.AbortNativeBase(); throw; }
    }
}
#endif
'''
SELECT=r'''
// 只选模块直接外类中的一个普通词法类层。证明绑定实际定义，不从运行时 __qualname__ 推断。
#[cfg(feature = "native-lexical-slots")]
pub fn nested_slot_candidates(package: &str, body: &[ast::Stmt]) -> Vec<(String, String)> {
    if has_open_bindings(body) { return Vec::new(); }
    let excluded = unstable_bindings(package, body);
    let mut parents = FxHashSet::<String>::default();
    let mut out = Vec::new();
    for stmt in body {
        let ast::Stmt::ClassDef(outer) = stmt else { continue; };
        if excluded.contains(&Name::from(outer.name.as_str())) || outer.type_params.is_some()
            || !outer.decorator_list.is_empty()
            || outer.arguments.as_ref().is_some_and(|a| !a.keywords.is_empty()
                || !matches!(a.args.as_ref(), [] | [ast::Expr::Name(_)])) { continue; }
        let mut names = FxHashSet::default();
        if !outer.body.iter().all(|stmt| match stmt {
            ast::Stmt::ClassDef(c) => names.insert(c.name.as_str()),
            ast::Stmt::FunctionDef(f) => names.insert(f.name.as_str()),
            ast::Stmt::Expr(e) => matches!(&*e.value, ast::Expr::StringLiteral(_)),
            ast::Stmt::Pass(_) => true,
            _ => false,
        }) { continue; }
        let mut current = Vec::new();
        for member in &outer.body {
            let ast::Stmt::ClassDef(c) = member else { continue; };
            if !c.decorator_list.is_empty() || c.type_params.is_some()
                || c.arguments.as_ref().is_some_and(|a| !a.keywords.is_empty()) { continue; }
            let base = match c.arguments.as_ref().map_or(&[][..], |a| a.args.as_ref()) {
                [] => String::new(),
                [ast::Expr::Attribute(a)] => {
                    let ast::Expr::Name(owner) = &*a.value else { continue; };
                    let key = format!("{}.{}", owner.id.as_str(), a.attr.as_str());
                    if !parents.contains(&key) { continue; }
                    key
                }
                _ => continue,
            };
            let mut fields = Vec::<String>::new();
            if !c.body.iter().all(|s| match s {
                ast::Stmt::Pass(_) => true,
                ast::Stmt::Expr(e) => matches!(&*e.value, ast::Expr::StringLiteral(_)),
                ast::Stmt::FunctionDef(f) => f.decorator_list.is_empty() && !f.is_async
                    && f.type_params.is_none() && !matches!(f.name.as_str(), "__slots__" | "__new__"
                        | "__init_subclass__" | "__class_getitem__" | "__mro_entries__" | "__prepare__"
                        | "__set_name__" | "__getattribute__" | "__setattr__" | "__delattr__"),
                ast::Stmt::Assign(a) if fields.is_empty()
                    && matches!(a.targets.as_slice(), [ast::Expr::Name(n)] if n.id.as_str()=="__slots__") => {
                    let ast::Expr::Tuple(t) = &*a.value else { return false; };
                    !t.elts.is_empty() && t.elts.iter().all(|e| {
                        let ast::Expr::StringLiteral(v) = e else { return false; };
                        let key = v.value.to_str();
                        if key.is_empty() || !key.bytes().all(|b| b == b'_' || b.is_ascii_alphanumeric()) { return false; }
                        fields.push(key.to_owned());
                        true
                    })
                }
                _ => false,
            }) || fields.is_empty() { continue; }
            let qual = format!("{}.{}", outer.name.as_str(), c.name.as_str());
            current.push(qual.clone());
            let proof = format!("@nested-slots:{qual}:{base}:{}", fields.join(","));
            out.push((qual, proof));
        }
        parents.extend(current);
    }
    out
}
'''
PLAN=r'''        #[cfg(feature = "native-lexical-slots")]
        for (qual, proof) in ryupy_hir::nested_slot_candidates(&source.package, &source.parsed.module.body) {
            selected.entry(source.name.clone()).or_default().insert(qual, proof);
        }
'''
ISSUE=r'''            #[cfg(feature = "native-lexical-slots")]
            if matches!(*op, RuntimeFn::LexicalClassPrepare) {
                if let [Operand::Const(Constant::Str(name)), Operand::Const(Constant::Str(qual)),
                        _, Operand::Array(bases)] = args.as_mut_slice()
                    && let Some(proof) = pending.get(qual.as_str())
                    && proof.starts_with("@nested-slots:")
                    && qual.rsplit_once('.').is_some_and(|(_, leaf)| leaf == name.as_str())
                    && bases.len() == usize::from(!proof.split(':').nth(2).unwrap_or_default().is_empty())
                {
                    *qual = pending.remove(qual.as_str()).unwrap();
                }
                continue;
            }
'''
def apply():
    # 仅在隔离的诊断工作树运行，默认编译不发布 嵌套非空 slots。
    from pathlib import Path
    root=Path.cwd()/'runtime/RyuPy.Runtime'
    def replace(name,before,after,n=1):
        path=root/(name+'.cs')
        s=path.read_text()
        if s.count(before)!=n: raise ValueError((name,before,s.count(before)))
        path.write_text(s.replace(before,after))
    def add(name,before,body,n=1):
        replace(name,before,'#if NATIVE_LEXICAL_SLOTS\n'+body+'\n#endif\n'+before,n)
    add("PyLexicalClassFactory","        internal string? LocalOrigin;", "        internal NestedSlotPlan? NestedSlots;")
    replace("PyLexicalClassFactory",
        """    public static object PrepareLexical(string name, string qualname, object? module, object?[] bases) =>
        PrepareLexicalForMode(name, qualname, module, bases, RuntimeFeature.IsDynamicCodeSupported);""",
        """    public static object PrepareLexical(string name, string qualname, object? module, object?[] bases)
    {
#if NATIVE_LEXICAL_SLOTS
        if (qualname.StartsWith("@nested-slots:", StringComparison.Ordinal))
            return PrepareNested(name, qualname, module, bases);
#endif
        return PrepareLexicalForMode(name, qualname, module, bases, RuntimeFeature.IsDynamicCodeSupported);
    }""")
    add("PyLexicalClassFactory", "            PyClass result;",
        """            if (current.NestedSlots is { } slots)
            {
                var nested = FinishNested(current, slots);
                current.Phase = 2;
                return nested;
            }""")
    def edit(file,anchor,extra):
        p=Path(file)
        data=p.read_text()
        assert data.count(anchor)==1
        p.write_text(data.replace(anchor,anchor+extra))
    edit("crates/ryupy-cli/Cargo.toml","[features]\n",'native-lexical-slots = ["ryupy-driver/native-lexical-slots"]\n')
    edit("crates/ryupy-driver/Cargo.toml","[features]\n",'native-lexical-slots = ["native-linked-diamond", "ryupy-hir/native-lexical-slots"]\n')
    edit("crates/ryupy-driver/runtime_bundle_build.rs",'        .arg("build")\n',
    "        .arg(if cfg!(feature = \"native-lexical-slots\") {\n            \"-p:NativeLexicalSlots=true\"\n        } else {\n            \"-p:NativeLexicalSlots=false\"\n        })\n")
    edit(root/"RyuPy.Runtime.csproj",'<TargetFramework>net10.0</TargetFramework>\n',
    "    <DefineConstants Condition=\"'$(NativeLexicalSlots)' == 'true'\">$(DefineConstants);NATIVE_LEXICAL_SLOTS;CIL_ENTRY_PROBE</DefineConstants>\n")
    (root/"PyNestedSlotProof.cs").write_text(LAYOUT)

    edit("crates/ryupy-hir/Cargo.toml","[features]\n","native-lexical-slots = []\n")
    edit("crates/ryupy-hir/src/lib.rs","pub use linked_diamond::{declared_slot_candidates, linked_ordinary_candidates};\n",
        '#[cfg(feature = "native-lexical-slots")]\npub use linked_diamond::nested_slot_candidates;\n')
    hir=Path("crates/ryupy-hir/src/linked_diamond.rs")
    hir.write_text(hir.read_text()+SELECT)
    driver=Path("crates/ryupy-driver/src/linked_diamond.rs")
    code=driver.read_text()
    before='        #[cfg(feature = "native-declared-slots")]\n'
    call='            if !matches!(\n'
    assert code.count(before)==code.count(call)==1
    driver.write_text(code.replace(before,PLAN+before).replace(call,ISSUE+call))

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

def oracle():
    for name,source in SOURCE.items():
        folder=OUT/name
        folder.mkdir()
        (folder/"input.source").write_text(source)
        row={"source":digest(source.encode()),"oracle":digest(EXPECTED[name].encode())}
        report["source"][name]=row
        with tempfile.TemporaryDirectory() as w:
            script=Path(w)/"entry.py"
            script.write_text(source)
            for tag,python,version in [("cp12",sys.executable,"3.12.13"),("cp13",os.environ["CP13"],"3.13.5")]:
                assert subprocess.check_output([python,"-ISB","-c","import sys; print(sys.implementation.name, sys.version.split()[0])"],text=True).strip()=="cpython "+version
                report["tools"][tag]=sha(python)
                p=subprocess.run([python,"-ISB",script],cwd=w,capture_output=True,timeout=30)
                (folder/(tag+".stdout")).write_bytes(p.stdout)
                (folder/(tag+".stderr")).write_bytes(p.stderr)
                assert p.stdout==EXPECTED[name].encode()
                if name=="conflict":
                    assert p.returncode==1 and p.stderr.splitlines()[-1]==CONFLICT.encode()
                else:
                    assert p.returncode==0 and not p.stderr

def bundle(legacy=False):
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    if legacy: target=target.with_name("legacy-target")
    assert not target.exists()
    cargo=["cargo","build","--locked","-p","ryupy-cli","--features",OLD if legacy else OLD+","+FEATURE,"--target-dir",str(target),"--message-format=json-render-diagnostics"]
    report["cargo"]=cargo
    save()
    log=OUT/("legacy-cargo.jsonl" if legacy else "cargo.jsonl")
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
        want={OLD} if legacy else {OLD,FEATURE}
        if key=="driver":
            want.add("native-abc-views")
            if not legacy: want.add("native-linked-diamond")
        assert set(row["features"])==want,row["features"]
    for key in ("ryupy_hir","ryupy_mir"):
        [flags]=[r["features"] for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]==key]
        report[key+"_features"]=flags
        assert set(flags)==({"native-abc-views"} if key=="ryupy_mir" else (set() if legacy else {FEATURE})),flags
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/("legacy-runtime_payload.rs" if legacy else payload.name))
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert (b"NestedSlotPlan\x00" in blob)==(not legacy)
    if not legacy: assert b"CilEntryProbe\x00" in blob
    assert blob in cli.read_bytes()
    report.update(runtime_sha256=digest(blob),runtime_payload_sha256=sha(payload),cli_sha256=sha(cli),cargo_log_sha256=sha(log))
    if legacy:
        check_source(BEFORE)
        assert not git("status","--porcelain")
        report["old_compiler"]={k:v for k,v in report.items() if k.endswith(("_features","_sha256")) or k=="cargo"}
        save()
        return
    check_source(AFTER)
    assert git("rev-parse","HEAD")==REV
    assert set(git("diff","--name-only").splitlines())==set(BEFORE)
    assert set(git("ls-files","--others","--exclude-standard").splitlines())==set(AFTER)-set(BEFORE)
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


def entries(file):
    rows=[json.loads(s) for s in file.read_text().splitlines()]
    assert rows and any(r["kind"]=="module" for r in rows)
    assert not any(r["kind"]=="native-template" for r in rows)
    return rows

def verify_calls(name,rows):
    from collections import Counter
    count=Counter(r["qualname"] for r in rows if r["kind"]=="function")
    assert [r["module"] for r in rows if r["kind"]=="module"]==["__main__","shapes"]
    assert sum(count.values())==8,count
    assert sum(n for k,n in count.items() if k and k.endswith(".__init__"))==3,count
    assert sum(n for k,n in count.items() if k and k.endswith(".owner"))==3,count
    assert sum(n for k,n in count.items() if k and k.endswith(".current"))==2,count
    return dict(count)

def childrun(name,mode,folder,work,exe,row):
    watch=folder/"on.jsonl"
    clean={"HOME":str(work),"TMPDIR":str(work),"PATH":"","LC_ALL":"C.UTF-8",
           "PYTHONHOME":"/absent","PYTHONPATH":"/absent"}
    if mode in ("jit","legacy"):
        clean["DOTNET_ROOT"]=os.environ["DOTNET_ROOT"]
    if name=="entry":
        off=run_process([exe],work,clean,folder/"off",90,folder,check=False)
        out,err=streams(folder,"off")
        assert not off["failure"] and off["exit"]==1 and out==b"direct 8 False\n" and err.splitlines()[-1]==GUARD.encode(),(out,err)
        row["same_image_off"]="top-level slots matched; nested refused"
        if mode=="legacy":
            row["status"]="old-selector-refusal"
            return
    active={**clean,FLAG:"1"}
    proc=run_process([exe],work,{**active,WATCH:str(watch)},folder/"on",90,folder,check=False)
    out,err=streams(folder,"on")
    row.update(exit=proc["exit"],stdout=digest(out),stderr=digest(err),diagnostic=err.decode(errors="replace")[:1600])
    save()
    assert not proc["failure"] and sha(exe)==row["image"]
    rows=entries(watch)
    if name in ERRORS:
        assert proc["exit"]==1 and not out and err.splitlines()[-1]==ERRORS[name].encode(), (out,err)
        assert not any(r["kind"]=="function" for r in rows)
    else:
        assert proc["exit"]==0 and not err and out==EXPECTED[name].encode(),(out,err)
        row["function_entries"]=verify_calls(name,rows)
    row["unknown_entries"]=sum(r["kind"]=="unknown" for r in rows)
    loaded=run_process([exe],work,{**active,"LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(work/"loader")},folder/"loaded",90,folder,check=False)
    raw=b"".join(p.read_bytes() for p in work.glob("loader.*"))
    (folder/"loader.log").write_bytes(raw)
    assert not loaded["failure"] and loaded["exit"]==proc["exit"] and streams(folder,"loaded")== (out,err)
    assert b"transferring control:" in raw and b"libc.so" in raw
    assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
    assert sha(exe)==row["image"]
    row["status"]="matched" if name=="entry" else "matched-ValueError" if name=="conflict" else "explicit-refusal"

def measure(name,mode):
    folder=OUT/name/mode
    folder.mkdir()
    row=report["runs"][name+"-"+mode]={"status":"preparing"}
    with tempfile.TemporaryDirectory(prefix="移动 NestedSlots ") as moved:
        dest=Path(moved)/"published"
        empty=Path(moved)/"empty"
        empty.mkdir()
        with tempfile.TemporaryDirectory(prefix="build-") as td:
            w=Path(td)
            main=w/"entry.py"
            main.write_text("import shapes\n")
            src=w/"src"
            src.mkdir()
            fixture=src/"shapes.py"
            fixture.write_text(SOURCE[name])
            build=w/"out"
            argv=[cli,"--native","build",main,"-o",build,"-I",src]
            if mode=="onefile":argv.append("--onefile")
            p=run_process(argv,w,env,folder/"build",1200,folder,check=False)
            err=streams(folder,"build")[1]
            assert sha(fixture)==report["source"][name]["source"] and sha(cli)==report["cli_sha256"]
            status,detail=build_status(p,err)
            row.update(build=status,build_diag=detail)
            if status!="built":
                print(err.decode(errors="replace")[:2500],flush=True)
                raise AssertionError((name,mode,detail))
            if mode in ("jit","legacy"):
                layout=built_product(err,build,"entry","jit")
                exe=layout.entry
                assert sha(layout.data/"RyuPy.Runtime.dll")==report["runtime_sha256"]
                row["runtime"]=report["runtime_sha256"]
                row["managed"]=sha(layout.data/"entry.dll")
            else:
                row["ilc"]=ilc_witness(build,err.decode(),main,folder,sha(main))
                exe=verified_native(build,SimpleNamespace(name="entry"),err,mode="onefile")
                assert list(exe.parent.iterdir())==[exe]
                dist=build/"entry.dist"
                assert dist.is_dir() and not any(p.suffix.lower() in (".py",".pyc") or "python" in p.name.lower() for p in dist.rglob("*"))
            managed=layout.data/"entry.dll" if mode!="onefile" else Path(row["ilc"]["inputs"]["entry.dll"]["ref"])
            pe=managed.read_bytes()
            row["fixture"]=sha(fixture)
            row["proof_strings"]={marker:(marker.encode("utf-16le") in pe) for marker in (
                "@slots:Anchor","@nested-slots:Base.Item::key,value",
                "@nested-slots:Derived.Node:Base.Item:left,next,prev,parent",
                "@nested-slots:Another.Item::other")}
            save()
            assert exe.name=="entry" and not exe.is_symlink()
            row["image"]=sha(exe)
            shutil.move(exe.parent,dest)
        assert not w.exists() and not main.exists() and not build.exists()
        for file in dest.rglob("*"):
            assert not file.is_symlink() and file.suffix.lower() not in (".py",".pyc") and "python" not in file.name.lower(),file
        target=dest/"entry"
        assert target.read_bytes()[:4]==b"\x7fELF" and sha(target)==row["image"]
        if mode in ("jit","legacy"):
            assert sha(dest/"internal/RyuPy.Runtime.dll")==row["runtime"]
            assert sha(dest/"internal/entry.dll")==row["managed"]
        row["relocated"]=True
        childrun(name,mode,folder,empty,target,row)
    save()

def run():
    global env
    assert not OUT.is_relative_to(ROOT) and FLAG not in os.environ and WATCH not in os.environ
    assert "RYUPY_RUNTIME_DIR" not in os.environ and "RYUPY_TEST_UUID_VALUES" not in os.environ
    assert git("rev-parse","HEAD")==REV and not git("status","--porcelain")
    report.update(tree=git("rev-parse","HEAD^{tree}"),gate=sha(__file__),carrier=os.environ["GITHUB_SHA"])
    for name in ("cargo","rustc","dotnet","uv"):
        tool=Path(shutil.which(name)).resolve(strict=True)
        report["tools"][name]=dict(sha256=sha(tool),version=subprocess.check_output([name,"--version"],text=True).strip())
    assert report["tools"]["dotnet"]["version"]=="10.0.403"
    assert report["tools"]["rustc"]["version"].startswith("rustc 1.99.1 ")
    assert report["tools"]["uv"]["version"].startswith("uv 0.13.4")
    check_source(BEFORE)
    report["base_blobs"]={p:git("rev-parse","HEAD:"+p) for p in BEFORE}
    report["stage"]="dual-cpython"
    save()
    oracle()
    env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT","MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    report["stage"]="legacy-isolated"
    bundle(True)
    measure("entry","legacy")
    report["stage"]="scratch overlay"
    save()
    apply()
    check_source(AFTER)
    report["overlay_sha256"]=AFTER
    (OUT/"overlay.diff").write_bytes(subprocess.check_output(["git","diff","--no-ext-diff"]))
    (OUT/"PyNestedSlotProof.cs").write_text(LAYOUT)
    report["stage"]="cargo+embedded"
    bundle()
    env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT","MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    failed=[]
    for name in SOURCE:
        report["stage"]="jit-"+name
        save()
        try: measure(name,"jit")
        except Exception:
            traceback.print_exc()
            report["runs"].setdefault(name+"-jit",{})["status"]="unverified"
            failed.append(name)
            save()
    assert not failed,("AOT skipped",failed)
    report["stage"]="onefile"
    save()
    for name in SOURCE: measure(name,"onefile")
    check_source(AFTER)
    report.update(stage="done",status="bounded-nested-slot-family")

if __name__=="__main__":
    assert __debug__ and sys.version_info[:3]==(3,12,13)
    ROOT=Path.cwd()
    OUT=Path(sys.argv[1]).resolve()
    OUT.mkdir()
    sys.path.insert(0,str(ROOT/"tests"))
    sys.path.insert(0,str(ROOT/"tests/cpython"))
    from run_projects_onefile import build_status,run_process,streams,verified_native,host_rid
    from support import built_product
    assert host_rid()=="linux-x64"
    report=dict(base=REV,status="pending",stage="initial",tools={},source={},runs={},full_slots=False,networkx=False)
    try:
        run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-1800:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Native nested slots:",report["stage"],report["status"],file=md)
            print("Explicit refusals are not positive compatibility results.",file=md)
            print("Base:",REV,"; trial overlay only. No provider, full slots, general MI or project result.",file=md)
            for k,v in report["runs"].items(): print("*",k,v.get("status"),file=md)

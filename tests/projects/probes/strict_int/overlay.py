"""只允许在指定临时 git worktree 叠加隔离入口，并核实最终树。"""
import os
from pathlib import Path
import shutil
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


base = Path.cwd()
here = Path(__file__).resolve().parent
if (base != Path(os.environ["RUNNER_TEMP"]).resolve() / "B"
        or git("rev-parse", "HEAD") != "18290fd7d30780aa84a8c2e8e5dde16bcee63767"
        or git("rev-parse", "HEAD^{tree}") != "8c0cf371d1d78a5b5f0124dfe231499d4e73df80"
        or git("status", "--porcelain")):
    raise ValueError("只允许干净的临时 B 树")


def edit(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise ValueError((path, old))
    path.write_text(source.replace(old, new))


def rep(path, old, new):
    edit(Path("crates/ryupy-" + path), old, new)


def insert(file, anchor, code):
    path = Path("runtime/RyuPy.Runtime") / (file + ".cs")
    edit(path, anchor, "#if STRICT_INT_PROBE\n" + code + "\n#endif\n" + anchor)


# 只拷贝手写的隔离实现及测试。工作目录不含历史产物或握手文件。
for dest, names in [
    ("runtime/RyuPy.Runtime", ["PyStrictInt.TestOnly.cs"]),
    ("runtime/RyuPy.Runtime.Tests", ["PyStrictIntTrialTests.cs", "PyStrictIntAbiTests.cs"]),
    ("crates/ryupy-hir/src", ["strict_int_trial.rs"]),
    ("tests", ["strict_int_source.py", "strict_int_trial.py"]),
]:
    for name in names:
        path = Path(dest) / name
        if path.exists():
            raise ValueError(path)
        shutil.copyfile(here / name, path)
for path, src in [
    ("crates/ryupy-hir/src/runtime_base_publication_tests.rs", "hir_cases.rs"),
    ("crates/ryupy-mir/src/ordinary_mi_tests.rs", "mir_cases.rs"),
]:
    with Path(path).open("a") as f:
        f.write("\n" + (here / src).read_text())

# HIR 必须在注册阶段识别定义位置。MIR 另校验真实表达式，使用独立的固定入口。
cf='#[cfg(feature = "strict-int-trial")]'
for target,deps in [('hir',[]),('mir',['hir']),('codegen-cil',['mir']),('driver',['mir','codegen-cil']),('cli',['driver'])]:
 f=', '.join('"ryupy-'+dep+'/strict-int-trial"' for dep in deps)
 rep(target+'/Cargo.toml','[features]','[features]\n# 整数布局冷入口诊断，仅供独立试验产物。\nstrict-int-trial = ['+f+']')
rep('hir/src/scope.rs','    pub(crate) ordinary_mi:',f'    {cf}\n    pub(crate) strict_int_trial: FxHashSet<TextRange>,\n    pub(crate) ordinary_mi:')
p='hir/src/runtime_bases.rs'
rep(p,'pub(crate) fn candidate',cf+'\n#[path = "strict_int_trial.rs"]\nmod strict_int_trial;\n\npub(crate) fn candidate')
rep(p,'    // 每次成功',f'    {cf}\n    strict_int_trial::register(statements, globals, module_vars, &declared);\n    // 每次成功')
rep(p,'            (runtime_name || builtin_runtime).then_some(base)',f'''            {cf}
            let builtin_runtime = builtin_runtime
                || (allow_builtin
                    && globals.strict_int_trial.contains(&class.range)
                    && !globals.names.contains_key(&name)
                    && !module_vars.contains_key(&name)
                    && matches!(crate::scope::resolve_builtin(name.as_str()), Some(Builtin::Int)));
            (runtime_name || builtin_runtime).then_some(base)''')
for file,n,field,val in [('class_hir',4,'pub deferred_runtime_base: bool,','pub strict_int_trial: bool,'),('lower',20,'deferred_runtime_base: false,','strict_int_trial: false,'),('lexical_class_registry',24,'deferred_runtime_base: false,','strict_int_trial: false,'),('class',8,'deferred_runtime_base,','strict_int_trial: globals.strict_int_trial.contains(&class_def.range),')]:
 a=' '*n;rep('hir/src/'+file+'.rs',a+field,a+field+'\n'+a+cf+'\n'+a+val)
p='mir/src/build_class.rs'
a='        let deferred_runtime_base = cls.deferred_runtime_base;'
rep(p,a,a+'''
        #[cfg(feature = "strict-int-trial")]
        let strict_int = cls.strict_int_trial
            && deferred_runtime_base
            && !cls.has_class_cell
            && matches!(base, Some(ClassBase::Runtime(expr)) if matches!(
                self.hir.functions[self.current_hir_fn].body.exprs[expr].kind,
                ryupy_hir::ExprKind::Builtin(ryupy_hir::Builtin::Int)
            ));''')
a='                Some(ClassBase::Runtime(expr)) => {'
rep(p,a,'                '+cf+'\n                Some(ClassBase::Runtime(expr)) if strict_int => vec![self.freeze_expression(expr)],\n'+a)
rep(p,'''        } else if deferred_runtime_base {
            (
                RuntimeFn::PrepareRuntimeDerivedClass,''','''        } else if deferred_runtime_base {
            let prepare = RuntimeFn::PrepareRuntimeDerivedClass;
            #[cfg(feature = "strict-int-trial")]
            let prepare = if strict_int { RuntimeFn::PrepareStrictIntClass } else { prepare };
            (
                prepare,''')
rep('mir/src/runtime_fn.rs','    PrepareRuntimeDerivedClass,','    PrepareRuntimeDerivedClass,\n    '+cf+'\n    PrepareStrictIntClass,')
rep('mir/src/lexical_class_abi.rs','        RuntimeFn::PrepareSiblingClass =>','        '+cf+'\n        RuntimeFn::PrepareStrictIntClass => (&[Str, Dynamic], Dynamic),\n        RuntimeFn::PrepareSiblingClass =>')
p='codegen-cil/src/class_refs.rs'
rep(p,'    pub prepare_runtime_derived:', '    '+cf+'\n    pub prepare_strict_int: MethodRefIndex,\n    pub prepare_runtime_derived:')
rep(p,'            prepare_runtime_derived:', '''            #[cfg(feature = "strict-int-trial")]
            prepare_strict_int: res.push_method_reference(
                method_ref! { static object @ops::PrepareStrictIntClass(string, object[]) },
            ),
            prepare_runtime_derived:''')
rep('codegen-cil/src/stackify_runtime.rs','        RuntimeFn::TraceAttach => {','''        #[cfg(feature = "strict-int-trial")]
        RuntimeFn::PrepareStrictIntClass => {
            ins.push(Instruction::call(ctx.runtime_refs.classes.prepare_strict_int))
        }
        RuntimeFn::TraceAttach => {''')
rep('codegen-cil/src/lexical_class_abi_tests.rs','            "PrepareRuntimeDerivedClass",','''            "PrepareRuntimeDerivedClass",
            msig! { static object(string, object[]) },
        ),
        #[cfg(feature = "strict-int-trial")]
        (
            "PrepareStrictIntClass",''')
rep('driver/runtime_bundle_build.rs','        .arg(records_diagnostics)','''        .arg(records_diagnostics)
        .arg(if cfg!(feature = "strict-int-trial") {
            "-p:StrictIntTrial=true"
        } else {
            "-p:StrictIntTrial=false"
        })''')
rep("hir/src/scope.rs", "    /// 同模块MI族定义只获得延后公开入口；实际基值仍必须逐值验证。",
    "    /// 整数试验仅认可本模块的直接定义位置。")
rep("hir/src/scope.rs", "    pub(crate) ordinary_mi:",
    "    /// 同模块MI族定义只获得延后公开入口；实际基值仍必须逐值验证。\n    pub(crate) ordinary_mi:")
anchor = "pub(crate) fn valid_values(runtime: RuntimeFn, args: &[Operand]) -> bool {"
rep("mir/src/fixed_runtime_abi.rs", anchor, anchor + """
    #[cfg(feature = "strict-int-trial")]
    if runtime == RuntimeFn::PrepareStrictIntClass {
        return matches!(args, [Operand::Const(Constant::Str(name)), Operand::Array(bases)]
            if !name.is_empty() && matches!(bases.as_slice(), [Operand::Local(_)]));
    }""")

# 真实类型身份、裸整数装箱、哈希与冷发布；禁止旧 API 获得 int 派生权限。
insert("PyBuiltinTypes", "        PyTuple tuple => MatchesTuple(value, tuple),",
       """        PyStrictInt cls => value is PyStrictInt.Value item && ReferenceEquals(item.Layout, cls),
        PyType root when value is PyStrictInt.Value =>
            ReferenceEquals(root, PyType.Get("int")) || ReferenceEquals(root, PyBaseObject.Type),
        PyType root when value is PyStrictInt =>
            ReferenceEquals(root, PyType.Get("type")) || ReferenceEquals(root, PyBaseObject.Type),""")
insert("PyBuiltinTypes", '        (_, PyTypingAlias { Name: PyAbc.ContextAlias }) =>',
       """        (PyStrictInt actual, PyStrictInt target) => ReferenceEquals(actual, target),
        (PyStrictInt, PyType root) => ReferenceEquals(root, PyType.Get("int")) || ReferenceEquals(root, PyBaseObject.Type),
        (PyStrictInt, PyClass) or (PyClass or PyType, PyStrictInt) => false,""")
# 仅 canonical int 的四个已登记描述符复用 GetAttr。普通接收者、其它类型和 PIC 判据不变。
insert("PyCollectionMethodCall", "        // 公共runtime调用已取得参数值",
       """        if (obj is PyType && ReferenceEquals(obj, PyType.Get("int"))
            && name is ("__new__" or "__int__" or "__index__" or "__hash__"))
            return CallValue(PyObject.GetAttr(obj, name), rawArgs, rawNames, rawValues);""")
insert("PyClassNamespace", "        if (cls is not PyClass target)",
       "        if (cls is PyStrictInt integer) return integer.Contains(name);")
insert("PyHash", "        IPyForeignObject foreign => foreign.Hash(),",
       "        PyStrictInt.Value integer => Of(integer.Exact()),")
insert("PyHash", "        if (a is IPyForeignObject left) return left.Compare(PyOps.Eq, b, false);",
       """        if (a is PyStrictInt.Value || b is PyStrictInt.Value)
        {
            if (a is PyStrictInt.Value x1) a = x1.Exact();
            if (b is PyStrictInt.Value y1) b = y1.Exact();
            if ((PyInt.IsInt(a) || a is double) && (PyInt.IsInt(b) || b is double)) return Equal(a, b);
            throw new PyNotImplementedError("probe supports numeric keys only");
        }""")
insert("PyHashResult", "        bool value => value ? 1 : 0,",
       "        PyStrictInt.Value v => UserHashResult(v.Exact()),")
insert("PyInstanceClassCell", "        var cls = GuardCellDescriptors(value);\n        if (cls.BaseClass is { } parent",
       "        if (value is PyStrictInt integer) { integer.Publish(); return; }")
insert("PyIntConstructor", "        if (integer is not (bool or int or long or BigInteger))",
       "        if (value is PyStrictInt.Value v) integer = v.Exact();")
insert("PyIntConstructor", "            if (value is string or PyBytes or PyByteArray) return PyIntText.Parse(value, 10);",
       "            if (value is PyStrictInt.Value v) return v.Exact();")
insert("PyObject", "        PyNativeObject native => native is PyTypingTypeVar ? PyTypingTypeVar.Type",
       """        PyStrictInt.Value integer => integer.Layout,
        PyStrictInt => PyType.Get("type"),""")
insert("PyObjectExceptions", '            "__init__" when ReferenceEquals(type, PyType.Get("ValueError"))',
       """            "__new__" or "__int__" or "__index__" or "__hash__" when ReferenceEquals(type, PyType.Get("int"))
                => PyStrictInt.Unbound(name),""")
insert("PyOpsMagic", "        IPyForeignObject foreign => foreign.Truth(),",
       "        PyStrictInt.Value integer => !integer.Bits.IsZero,")
insert("PyOrdinaryClassFinalize", "        if (PyTypingNamedTuple.TryFinishDefinition(value)) return;",
       "        if (value is PyStrictInt integer) { integer.Finish(); return; }")
anchor = """    <DefineConstants Condition="'$(TraceAdapterTest)'"""
edit(Path("runtime/RyuPy.Runtime/RyuPy.Runtime.csproj"), anchor,
     """    <DefineConstants Condition="'$(StrictIntTrial)' == 'true'">$(DefineConstants);STRICT_INT_PROBE</DefineConstants>
""" + anchor)
git("add", "--", "crates", "runtime", "tests")
git("diff", "--cached", "--check")
tree = git("write-tree")
print("overlay tree", tree)
if tree != "34df9ecf713cef921276b9d0cfc49cf687297a61":
    raise ValueError(tree)

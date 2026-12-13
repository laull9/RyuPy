"""仅在仓外 git archive 投影私有模块链；双向核对已验证的每个原生文件，不动 checkout。"""
from hashlib import sha1
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
GROUP = "NATIVE_MODULE_CHAIN"

# Git blob：左侧必须为冻结源码，右侧必须等于隔离 .NET 88 断言所测的文件。
RUNTIME = {
    "PyClassOps.cs": ("176f215a4dd8020a82bd7d6ffcbfc3e234595553", "4bf5b2d128b9444b358a6242a6fcc8e261bdc138"),
    "PyExplicitSuper.cs": ("0019c02d9d2a65ca0dd96bcafe8def9b8ff58225", "ef928e4865161084ef1d2c2d72fa7c351083ad60"),
    "PyLexicalSuper.cs": ("a76c506329ceb1f02b470ac9420d201fda03a0ea", "d64e5467ceed56dd7485bbb0fbed1647a944e5fc"),
    "PyModuleConstructor.cs": ("916401b3ca164ba05f3d6a60a104f5310d321c81", "28cdd46a4aa3c3ab3aabc7c290a9385841b55e09"),
    "PyModuleInstances.cs": ("b106004e1712fd9c2c60b943cb9dad0a060341ad", "3d4b9db40317a1c37c63cc3584f49e81d5bce885"),
    "PyModuleMethodCapture.cs": ("ce87bff7d83eef208dc35e670c3cf02a69f468b1", "832422829b8b462762aca34a322e704fbec4cbc4"),
    "PyModuleSubclass.cs": ("ecbeb4550c5b05dd30114919c2e4744d7b6ae9da", "b21afa8e4bd90d1c451253ce29e01524a385ca68"),
    "PyModules.cs": ("4a1087fa190c2fbc5b3ff46795ea7aaa6f8dab38", "6287c1c8bfb82c8a119d106e0ea4fabd6c8148b2"),
    "PyObject.cs": ("91328ede300061b2f9ee47a0f1f86521732829b6", "6ea191eed00415f75ad399668c3b320236ff78fd"),
    "PyObjectSuper.cs": ("8b4ed7a6898f7ec3ceca32e73b77428a59e23ad1", "c463f40513950a3c7dfff252f079d7623dff9724"),
    "PyRuntimeBases.cs": ("aaf98a2c5093f9ac829802aef304436e62ef0977", "11c4504fb581f1f409828f73217448752fffe5c2"),
    "RyuPy.Runtime.csproj": ("8c67df2531d7d64e5b67bc595889e35834059463", "93166e3f8a71e4e9401c3ed3945171d1b085ef67"),
}
CARGO = {
    "ryupy-cli/Cargo.toml": "89517b5132b7849ebf0c56c82b6ede0c807eb7b5",
    "ryupy-driver/Cargo.toml": "504ac2a5ca3db4269bd298c2574cf0bbcb2c8276",
    "ryupy-driver/runtime_bundle_build.rs": "8c71e432a182e2f8fa148f8951110b805866cb1d",
}


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def blob(data):
    return sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def project(folder):
    folder = folder.resolve()
    require(not folder.is_relative_to(REPO) and not (folder / ".git").exists(), "仅限仓外隔离源码")
    code = {}

    def check(rel, digest):
        path = folder / rel
        require(path.resolve() == path and blob(path.read_bytes()) == digest, "原始文件漂移：" + rel)
        code[path.name if rel.startswith("runtime/") else rel.split("/", 1)[1]] = path.read_text()

    for key, pair in RUNTIME.items():
        check("runtime/RyuPy.Runtime/" + key, pair[0])
    for key, digest in CARGO.items():
        check("crates/" + key, digest)

    # 保护旧分支。先定位唯一语句，选择前插或条件替换；最终结果必须仍与已验 blob 一致。
    def guarded(cls, anchor, replacement, span=0, after=None):
        key = cls + ".cs"
        lines = code[key].splitlines(keepends=True)
        i, = [n for n, line in enumerate(lines) if line.strip() == anchor and (not after or lines[n-1].strip() == after)]
        old = "".join(lines[i:i+span])
        lines[i:i+span] = ["#if " + GROUP + "\n", replacement + "\n",
                           "#else\n" + old if span else "", "#endif\n"]
        code[key] = "".join(lines)

    code["PyModuleSubclass.cs"] = (HERE / "ModuleChain.cs.in").read_text()
    guarded("PyClassOps", 'if (baseClass.HasModuleLayout) throw new PyNotImplementedError("indirect module subclass");',
            """                    if (baseClass.HasModuleLayout)
                    {
                        baseClass.RequireModuleLayout();
                        cls.BaseClass = baseClass;
                        cls.HasModuleLayout = true;
                        cls.IsNativeRuntimeClass = true;
                        break;
                    }""", 1)
    guarded("PyExplicitSuper", 'bool dictReceiver = args.Length == 2 && args[1] is (PyInstance { Class.HasDictC3Layout: true } or PyClass { HasDictC3Layout: true });',
            """        if (start.HasModuleLayout && args.Length == 2 && args[1] is PyModule module)
        {
            start.RequireModuleLayout();
            if (PyModuleConstructor.IsReceiver(module, start)) return new PySuper(start, module);
            throw Unrelated();
        }""")
    guarded("PyLexicalSuper", "&& ReferenceEquals(PyModuleConstructor.ActualType(module), start))",
            "            && PyModuleConstructor.IsReceiver(module, start))", 1)
    guarded("PyModuleConstructor", "else if (dict.TryGet(name, out value)) return true;",
            "        else if (Subtypes.TryGetValue(module, out var actual)) value = ReadSubclass(module, dict, actual, name);")
    guarded("PyModuleConstructor", 'if (Subtypes.TryGetValue(module, out var owner) && owner.Attributes.ContainsKey("__getattr__"))',
            '        if (Subtypes.TryGetValue(module, out var owner) && owner.TryLookup("__getattr__", out _, out _))', 1)
    guarded("PyModuleInstances", "if (!state.DeleteIfPresent(name))", "        PyModuleConstructor.GuardMutation(module, name);")
    guarded("PyModuleMethodCapture", "return receiver is PyModule or PySuper or PyNamedTupleInstance or PyStringInstance or PyListInstance or PyDictInstance",
            "        if (receiver is PyClass { HasModuleLayout: true }) return true;")
    guarded("PyModules", "set(this, name, value);",
            "        if (instanceGlobals && Metadata is null && ForeignObject is null) PyModuleConstructor.GuardMutation(this, name);")
    guarded("PyObject", "PyInstance instance => instance.Class,",
            "        PyModule module when PyModuleConstructor.ActualType(module) is PyClass actual => actual,", after="PyClass cls => cls,")
    guarded("PyObject", "PyModule { NativeClassDescriptor: true } module => ReferenceEquals(PyModuleConstructor.ActualType(module), cls),",
            "        PyModule { NativeClassDescriptor: true } module => PyModuleConstructor.IsReceiver(module, cls),", 1)
    guarded("PyObject", "if (cls.HasModuleLayout) return PyModuleIdentity.Root;",
            "                if (cls.HasModuleLayout) return (object?)cls.BaseClass ?? PyModuleIdentity.Root;", 1)
    guarded("PyObject", "PyTypingGenericProtocols.GuardDescriptorRead(cls, raw);",
            """        if (cls.HasModuleLayout && raw is PyInstance)
            return PyModuleConstructor.BindModule(raw, owner, null, cls);""")
    guarded("PyObjectSuper", "if (super.Owner.HasModuleLayout && super.Self is PyModule module",
            """        if (super.Owner.HasModuleLayout && super.Self is PyModule module
            && PyModuleConstructor.IsReceiver(module, super.Owner))
            return PyModuleConstructor.ReadSuper(module, super.Owner, name);""", 3)
    guarded("PyRuntimeBases", "if (ReferenceEquals(value, PyModuleIdentity.Root) && PyProvider.Current is null)",
            """        if (value is PyClass { HasModuleLayout: true } moduleType)
        {
            moduleType.RequireModuleLayout();
            return moduleType;
        }""")
    project = "RyuPy.Runtime.csproj"
    code[project] = code[project].replace("    <!-- 符号随同一DLL",
        """    <DefineConstants Condition="'$(NativeModuleChain)' == 'true' and '$(NativeModuleSubclass)' == 'true'">$(DefineConstants);NATIVE_MODULE_CHAIN</DefineConstants>
    <!-- 符号随同一DLL""").replace('  <Import Project="RuntimeDependencies.props" />',
        """  <Target Name="RequireNativeModuleSubclass" BeforeTargets="CoreCompile"
          Condition="'$(NativeModuleChain)' == 'true' and '$(NativeModuleSubclass)' != 'true'">
    <Error Text="NativeModuleChain requires NativeModuleSubclass=true." />
  </Target>
  <Import Project="RuntimeDependencies.props" />""")
    for key, values in RUNTIME.items():
        require(blob(code[key].encode()) == values[1], "候选文件漂移：" + key)

    # 不从环境猜 feature；Cargo 依赖和嵌入式 Runtime 构建参数都必须显式一致。
    for key, feature in [("ryupy-cli/Cargo.toml", '["native-module-subclass", "ryupy-driver/native-module-chain"]'),
                         ("ryupy-driver/Cargo.toml", '["native-module-subclass"]')]:
        code[key] = code[key].replace("[features]\n", "[features]\nnative-module-chain = " + feature + "\n")
    driver = "ryupy-driver/runtime_bundle_build.rs"
    old = '        .arg(if cfg!(feature = "native-module-subclass") {'
    require(code[driver].count(old) == 1, "driver 入口变化")
    code[driver] = code[driver].replace(old, """        .arg(if cfg!(feature = "native-module-chain") {
            "-p:NativeModuleChain=true"
        } else {
            "-p:NativeModuleChain=false"
        })
""" + old)
    require({k:blob(code[k].encode()) for k in CARGO} == {
        "ryupy-cli/Cargo.toml": "7fa0e86c855322e189e849d54bb54120bec14a31",
        "ryupy-driver/Cargo.toml": "4544237a3759e902274ef566edb151045bd4755f",
        "ryupy-driver/runtime_bundle_build.rs": "cd7f0651b6debf1049c5665457ff58f34ba2167f",
    }, "Cargo 投影漂移")
    for key, data in code.items():
        path = folder / ("crates" if key in CARGO else "runtime/RyuPy.Runtime") / key
        path.write_text(data)
    return {k: blob(v.encode()) for k, v in code.items()}

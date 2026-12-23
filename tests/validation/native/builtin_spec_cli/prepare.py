"""对锁定产品的单独 worktree 做可验证源码投影；不改产品树、原八项或解码器。"""
from pathlib import Path
import subprocess
import sys

BASE = "7ce14a7c13c0c893f604ba56d03992ade7924b58"
TREE = "461209b557029c900ff5b10eff7504a7b284bea3"
stage = Path(sys.argv[1]).resolve(strict=True)
source = Path(__file__).resolve().parent
p = stage / "runtime/RyuPy.Runtime"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=stage).decode().strip()


def replace(file, a, b):
    target = p / file
    text = target.read_text()
    assert text.count(a) == 1, file
    target.write_text(text.replace(a, b))


assert __debug__ and sys.flags.isolated
assert stage.parent == Path(sys.argv[2]).resolve(strict=True) and stage.name == "spec-candidate"
assert git("rev-parse", "HEAD") == BASE and not git("status", "--porcelain")
for file, blob in [("inputs.py", "8fc07652ad27b16476f69d4fdf32d94d0e549934"),
                   ("run.py", "0b9b4677be968e6a84635eb8c45e94587b98ebb0")]:
    assert git("hash-object", source.parent / "module_globals_cli" / file) == blob

replace("RyuPy.Runtime.csproj",'    <DebugType>embedded</DebugType>',"""    <DebugType>embedded</DebugType>
    <DefineConstants Condition="'$(NativeBuiltinSpec)' == 'true'">$(DefineConstants);NATIVE_BUILTIN_SPEC</DefineConstants>""")
replace("PyModuleBuiltins.cs",'    internal static readonly PyDict Default = Create();',"""#if NATIVE_BUILTIN_SPEC
    private static class ProviderDefault { internal static readonly PyDict Values = Create(); }
    internal static PyDict Default => PyProvider.Current is null
        ? PyBuiltinMetadata.Native.Values : ProviderDefault.Values;
#else
    internal static readonly PyDict Default = Create();
#endif""")
replace("PyNativeModules.cs",'            static key => PyModuleBuiltins.Default.TryGet(key, out var value) ? value',"""#if NATIVE_BUILTIN_SPEC
            PyProvider.Current is null ? PyBuiltinMetadata.Reader :
#endif
            static key => PyModuleBuiltins.Default.TryGet(key, out var value) ? value""")
replace("PyNativeModules.cs",'            static (_, _, _) => throw new PyNotImplementedError("rebinding the builtins module is not supported"));',"""#if NATIVE_BUILTIN_SPEC
            PyProvider.Current is null ? PyBuiltinMetadata.Set :
#endif
            static (_, _, _) => throw new PyNotImplementedError("rebinding the builtins module is not supported"));""")
replace("PyModules.cs",'    internal bool IsNativeRegistration { get; }',"""    internal bool IsNativeRegistration { get; }
#if NATIVE_BUILTIN_SPEC
    internal bool SharedBuiltins => IsNativeRegistration && ForeignObject is null && PyProvider.Current is null
        && ReferenceEquals(get, PyBuiltinMetadata.Reader);
#endif""")
replace("PyModules.cs",'        if (instanceGlobals) return get(name);',"""#if NATIVE_BUILTIN_SPEC
        // 只从权威内建字典读取；删后不能再由静态元数据或旧槽默认值补出名字。
        if (SharedBuiltins) return get(name);
#endif
        if (instanceGlobals) return get(name);""")
replace("PyAttributeDeletion.cs",'        if (value is PyModule module && !PyModuleInstances.IsInstance(module)',"""#if NATIVE_BUILTIN_SPEC
        if (value is PyModule { SharedBuiltins: true } && PyBuiltinMetadata.Metadata(name)) return;
#endif
        if (value is PyModule module && !PyModuleInstances.IsInstance(module)""")
replace("PyModuleInstances.cs",'    internal static void DeleteAttr(PyModule module, string name)\n    {',"""    internal static void DeleteAttr(PyModule module, string name)
    {
#if NATIVE_BUILTIN_SPEC
        if (module.SharedBuiltins) { PyBuiltinMetadata.Delete(name); return; }
#endif""")

with (p / "PyBuiltinMetadata.cs").open("xb") as handle:
    handle.write((source / "PyBuiltinMetadata.cs.in").read_bytes())
git("add", "--", "runtime/RyuPy.Runtime")
git("diff", "--cached", "--check", BASE)
assert git("write-tree") == TREE
assert not git("diff", "--name-only")
print("native-spec-projection", BASE, TREE)

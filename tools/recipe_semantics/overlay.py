"""只改临时 git archive。复用已审 S2 模板的主体与受限绑定；不启用任何探针。"""
from pathlib import Path
import hashlib
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = Path("runtime/RyuPy.Runtime")
TARGET = {
    "PyDeque.cs": "795cc19da6eb276b4ff3f564033147eafa2c286e",
    "PyRegexPattern.cs": "987e979f91ac4b760d451a8873f12ca3b7001f41",
    "PyPicMethods.cs": "3b8113e4ccb29d3aecf271e0c86819428d36f99c",
    "NativeRecipes.cs": "dd28e2aac3454f88fafe8ffb1816ce9a4351711c",
}


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def source_map():
    files = subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD", "--", ROOT,
                                     "runtime/Directory.Build.props"], cwd=REPO)
    return {Path(f.split("\t", 1)[1]): f.split("\t", 1)[0].split()[2]
            for f in files.decode().split("\0") if f}


def verify(folder, changed):
    assert folder == folder.resolve(strict=True) and not folder.is_relative_to(REPO)
    assert not any((p / ".git").exists() for p in (folder, *folder.parents))
    files = source_map()
    if changed:
        files.update({ROOT / name: h for name, h in TARGET.items()})
    entries = list(folder.rglob("*"))
    assert not any(p.is_symlink() for p in entries)
    assert {p.relative_to(folder) for p in entries if not p.is_dir()} == files.keys()
    for rel, h in files.items():
        f = folder / rel
        assert f.is_file() and f.stat().st_nlink == 1 and blob(f.read_bytes()) == h, rel
    return len(files)


def section(text, first, last):
    assert text.count(first) == 1 and text.count(last) == 1
    a, b = text.index(first), text.index(last)
    assert a < b
    return text[a:b]


def put(text, anchor, new):
    assert text.count(anchor) == 1
    return text.replace(anchor, new)


def recipe(s):
    assert blob(s.encode()) == "d449a63ebf2c3d2167c9746684693284c5e6033b"
    family = section(s, "    internal sealed class Family", "        internal Family(")
    family = put(family, "        private readonly object?[] _defaults;", """        private readonly Parameter[] _rows;
        private readonly int _required;
        private readonly object?[] _defaults;""")
    return ("""// 本文件仅进入私有候选副本。公开读取保持独立函数与可写元数据，
// 直接调用的参数元数据不交给 PyFunction、反射入口或回调。
""" + section(s, "using System;", "// 实验只用于") +
            """internal static class NativeRecipes
{
    // null 仅代表必填槽。只接收只读名称、位置种类及不可变整型常量；
    // 不接收 object 类型默认值、运行时对象或共享的签名/默认数组。
    internal readonly record struct Parameter(string Name, long? Default = null, bool PositionalOnly = false);

    private static bool Position(object? value) => value is long n && n >= int.MinValue && n <= int.MaxValue;

    private static class Pattern
    {
""" +
            section(s, "        internal static readonly Family", '            ["string", "pos"') +
            """            [new("string"), new("pos", 0L), new("endpos", (long)int.MaxValue)],
""" + section(s, "            static a =>", "    // 声明限") + """    internal static Family<PyRegexPattern>? TextFor(PyRegexPattern p) =>
        p is { BytePattern: null, ScannerPlan: null } ? Pattern.Text : null;

""" +
            section(s, "    internal static bool TryCall", "            PyRegexPattern {") +
            """            PyRegexPattern p when TextFor(p) is { } text => text.Call(p, name, args, out result),
            PyDeque q => PyDeque.Ends.Insertion.Call(q, name, args, out result),
            _ => false
        };
    }

""" + family + """        internal Family(string[] operations, Parameter[] rows, Func<object?[], bool> plain,
            Func<T, string, object?[], object?> invoke, bool prepareBindingError)
        {
            if (rows.Length is < 1 or > 3) throw new ArgumentException(nameof(rows));
            _rows = (Parameter[])rows.Clone();
            _plain = plain;
            _invoke = invoke;
            _prepareBindingError = prepareBindingError;
            int requiredCount = 0;
            var flags = new string[_rows.Length];
            for (int i = 0; i < _rows.Length; i++)
            {
                bool required = !_rows[i].Default.HasValue;
                if (required)
                {
                    if (requiredCount != i) throw new ArgumentException(nameof(rows));
                    requiredCount++;
                }
                flags[i] = required ? "0" : "1";
            }
            _required = requiredCount;
            _defaults = Defaults();
            foreach (var op in operations)
                _methods.Add(op, PySignature.Create(op, Names(), Kinds(), flags));
        }

        private string[] Names() => Array.ConvertAll(_rows, static p => p.Name);
        private string[] Kinds() => Array.ConvertAll(_rows, static p => p.PositionalOnly ? "posonly" : "pos");

        // 每次取值都重新装箱；浅 Clone 会泄漏公开大整数的 is 身份。
        private object?[] Defaults() => Array.ConvertAll<Parameter, object?>(_rows, static p => (object?)p.Default);

        internal bool TryRead(T owner, string name, out PyFunction? result)
        {
            result = name is not null && _methods.ContainsKey(name) ? Fresh(owner, name) : null;
            return result is not null;
        }

        private PyFunction Fresh(T owner, string name)
        {
            // 闭包只捕获这次读取的接收者、实际名称和无状态正文，不捕获私有绑定副本。
            var invoke = _invoke;
            object? Body(object?[] bound) => invoke(owner, name, bound);
            return _prepareBindingError
                ? PyRegex.Function(name, Names(), Defaults(), _required, Body, Kinds())
                : PyNativeFunctions.Create(name, Names(), Defaults(), _required, Body, Kinds());
        }

        // 调用前禁止获取回调值；绑定后绝不回退。正文不得保留数组或泄漏私有装箱值。
""" + section(s, "        internal bool Call(", "#endif"))


def transform(methods, deque, pattern, template):
    for i in range(3):
        marker = f"""        fallbackArgs[{i}] = a{i};
        return CallMethodFallback(site, obj, name, fallbackArgs);"""
        methods = put(methods, marker, f"""        fallbackArgs[{i}] = a{i};
#if RYUPY_EXPERIMENTAL_SEALED_RECIPES
        if (obj is PyNativeObject && Enabled && (uint)site < MaxSites && NativeRecipes.TryCall(obj, name, fallbackArgs, out object? immediate))
            return immediate;
#endif
        return CallMethodFallback(site, obj, name, fallbackArgs);""")
    # 只替换原有文本分支；字节和扫描器分支保持原字节。
    text = section(pattern, '        "match" or "search" or "fullmatch" or "findall" or "finditer" =>\n'
                           '            PyRegex.Function(name, ["string", "pos", "endpos"], [null, 0L, (long)int.MaxValue]',
                   '        "sub" or "subn" => PyRegex.Function(name, ["repl", "string", "count"], [null, null, 0L], 2,\n            args => Substitute(')
    pattern = put(pattern, text, "")
    anchor = "        _ => throw Missing(name),"
    pattern = pattern.replace(anchor, """        _ when NativeRecipes.TextFor(this) is { } text && text.TryRead(this, name, out var boundMethod) => boundMethod,
""" + anchor, 1)
    deque = put(deque, section(deque, '        "append" => Method', '        "pop" => Method'), "")
    deque = put(deque, anchor, """        _ when Ends.Insertion.TryRead(this, name, out var boundMethod) => boundMethod,
""" + anchor)
    append = "    private void Append(object? value, bool left)"
    deque = put(deque, append, """    internal static class Ends
    {
        internal static readonly NativeRecipes.Family<PyDeque> Insertion = new(
            ["append", "appendleft"], [new("value", PositionalOnly: true)],
            static _ => true,
            static (q, op, b) => { q.Append(b[0], op == "appendleft"); return null; },
            prepareBindingError: false);
    }
""" + append)
    result = {"PyPicMethods.cs": methods, "PyDeque.cs": deque, "PyRegexPattern.cs": pattern,
              "NativeRecipes.cs": recipe(template)}
    assert {k: blob(v.encode()) for k, v in result.items()} == TARGET
    return result


def apply(folder):
    verify(folder, False)
    source = folder / ROOT
    result = transform(*[(source / name).read_text() for name in ("PyPicMethods.cs", "PyDeque.cs", "PyRegexPattern.cs")],
                       (HERE.parent / "recipe_alloc/NativeRecipes.cs.txt").read_text())
    for name, text in result.items():
        dest = source / name
        with dest.open("xb" if name == "NativeRecipes.cs" else "wb") as f:
            f.write(text.encode())
    verify(folder, True)

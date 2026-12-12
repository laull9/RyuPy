"""GNU .mo 私有查找内核与固定 CPython 同次差分。只使用临时测试目录，不注册 Python 模块。"""
import base64
import gettext
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
KEYS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <AssemblyName>RyuPy.Runtime.Tests</AssemblyName>
    <TargetFramework>net10.0</TargetFramework>
    <OutputType>Exe</OutputType>
    <Nullable>enable</Nullable>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
    <InvariantGlobalization>true</InvariantGlobalization>
  </PropertyGroup>
  <ItemGroup>
    <ProjectReference Include="$(RuntimeProject)" />
  </ItemGroup>
</Project>
"""
PROBE = """// 只允许显式注入的目录标识，不读取磁盘或宿主环境。
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using System.Text.Json;
using RyuPy.Runtime;

var files = new Dictionary<string, byte[]>(StringComparer.Ordinal);
var store = new PyTranslationStore(
    (domain, locale) => files.ContainsKey(locale + "/" + domain) ? locale + "/" + domain : null,
    id => files[id]);

while (Console.ReadLine() is string line)
{
    using var doc = JsonDocument.Parse(line);
    JsonElement q = doc.RootElement;
    string op = q[0].GetString()!, domain = q[1].GetString()!;
    if (op == "put")
    {
        files[q[2].GetString()! + "/" + domain] = q[3].GetBytesFromBase64();
        continue;
    }
    if (op == "outside")
    {
        try { store.ForDomain(domain, new Dictionary<string, string> { ["LANGUAGE"] = "fr" }); }
        catch (NotSupportedException) { continue; }
        throw new Exception("unsupported catalog silently accepted");
    }
    var vars = q[2].Deserialize<Dictionary<string, string>>()!;
    var languages = q[3].Deserialize<string[]>();
    string? context = q[4].GetString();
    string key = q[5].GetString()!;
    string? count = q[6].GetString();
    try
    {
        if (op == "all" || op == "first")
        {
            Console.WriteLine(JsonSerializer.Serialize(store.Find(domain, vars, languages, op == "all")));
            continue;
        }
        var t = op == "domain" ? store.ForDomain(domain, vars) : store.Load(domain, vars, languages, op == "fallback");
        string text = count == null ? t.Get(key, context)
            : t.NGet(key, key + "s", BigInteger.Parse(count, CultureInfo.InvariantCulture), context);
        Console.WriteLine(JsonSerializer.Serialize(text));
    }
    catch (PyException ex) { Console.WriteLine(JsonSerializer.Serialize(new[] { "error", ex.PyTypeName })); }
    catch (PyMoCatalog.ShortStructure) { Console.WriteLine("[\\"error\\",\\"short-structure\\"]"); }
}
"""


def mo(messages, *, endian="<", plural="n != 1", count=2, charset="UTF-8", version=0, header=None):
    """生产两张偏移表和带 NUL 的字段，允许覆盖元数据或完全省略。"""
    if header is None:
        header = (f"Content-Type: text/plain; charset={charset}\n"
                  f"Plural-Forms: nplurals={count}; plural={plural};\n")
    if header:
        messages = {"": header, **messages}
    rows = sorted((key.encode(charset), value.encode(charset)) for key, value in messages.items())
    size = len(rows)
    payload = bytearray()
    tables = bytearray()
    for column in range(2):
        for row in rows:
            data = row[column]
            offset = 28 + 16 * size + len(payload)
            tables.extend(struct.pack(endian + "II", len(data), offset))
            payload.extend(data + b"\0")
    return struct.pack(endian + "7I", 0x950412DE, version, size, 28, 28 + 8 * size, 0, 0) + tables + payload


def cases():
    def put(lang, domain, data):
        return ["put", domain, lang, base64.b64encode(data).decode()]

    def query(domain="sample", op="load", key="hello", n=None, context=None, langs=None, env=("fr:de",)):
        return [op, domain, dict(zip(KEYS, env)), langs, context, key, None if n is None else str(n)]

    yield put("fr", "sample", mo({"hello": "bonjour", "empty": "", "menu\4open": "ouvrir",
                                  "item\0things": "objet\0objets", "menu\4item\0items": "choix\0choix+",
                                  "open": "ouvert", "blank\0blanks": "juste\0"}, plural="n > 1"))
    yield put("de", "sample", mo({"hello": "hallo", "only-de": "nur-de", "empty": "nicht-leer",
                                  "item\0items": "Stück\0Stücke", "other\0others": "eins\0viele",
                                  "menu\4extra": "mehr", "menu\4other\0others": "eine\0mehrere"},
                                 endian=">", version=1 << 16))
    yield put("zh_CN.UTF-8", "sample", mo({"hello": "你好"}))
    yield put("C.UTF-8", "sample", mo({"hello": "C-UTF8"}))
    yield put("fr_FR.UTF-8@news", "sample", mo({"hello": "spécial"}))
    for env in [("fr:de", "de", "de", "de"), ("", "de", "fr", "fr"), ("", "", "fr", "de"),
                ("", "", "", "de"), (), ("C:fr",), ("POSIX:de",), ("C.UTF-8:de",),
                ("zz:fr:de",), ("de:C:fr",), ("zh_cn.utf8",), ("fr:fr_FR:de:fr",),
                ("fr_FR.UTF-8@news:de",), ("fr::de",)]:
        for op in ("first", "all", "domain"):
            yield query(op=op, env=env)
        for n in (0, 1, 2):
            yield query(op="domain", key="item", n=n, env=env)
    for langs in ([], ["de"], ["fr"], ["fr", "fr_FR", "de", "C", "zh"], ["C", "de"]):
        yield query(op="all", langs=langs)
        yield query(key="only-de", langs=langs)
    for key in ("item", "only-de", "other", "extra", "hello", "open", "empty", "blank", "missing"):
        for context in (None, "menu", "", "unknown"):
            for n in (None, -1, 0, 1, 2, 2**120):
                yield query(key=key, n=n, context=context)
                yield query(key=key, n=n, context=context, op="domain")
    for op in ("load", "fallback", "domain"):
        for n in (None, 0, 1, 2):
            yield query("absent", op, n=n)
    yield put("fr", "latin", mo({"café": "été"}, charset="ISO-8859-1"))
    yield query("latin", key="café")
    for domain, rule in (("three", "n == 0 ? 0 : n == 1 ? 1 : 2"), ("overflow", "n"),
                         ("negative", "0-n"), ("div", "n ? 1/n : n/0")):
        yield put("fr", domain, mo({"item\0items": "zéro\0un\0deux", "hello": "simple"}, plural=rule, count=2))
        yield put("de", domain, mo({"item\0items": "ein\0viele"}, header=""))
        for n in (None, -5, 0, 1, 2, 3, 2**120):
            yield query(domain, key="item", n=n)
            yield query(domain, op="domain", key="item", n=n)
    yield put("fr", "late", mo({"hello": "direct"}, plural="n/0"))
    for key in ("hello", "missing"):
        yield query("late", key=key)
        yield query("late", "domain", key=key)

    corrupt = bytearray(mo({"hello": "bad"}))
    struct.pack_into("<I", corrupt, 32, 0xFFFFFFFF)
    bad = {"magic": b"XXXX", "short": b"X", "header": mo({})[:18], "table": mo({})[:30],
           "version": mo({}, version=2 << 16), "bounds": corrupt, "invalid": mo({}, plural="n $ 2"),
           "syntax": mo({}, plural="n+!n"), "twonuls": mo({"a\0b\0c": "x"}),
           "badmeta": mo({}, header="Plural-Forms: nplurals=2\n"),
           "badtype": mo({}, header="Content-Type: no-charset\n"),
           "damaged": mo({"hello": "bad"}).replace(b"bad\0", b"\xffad\0")}
    # 每个截断点，包括空表、未结束的值和短长度字段。
    complete = mo({"item\0items": "A\0B"}, endian=">")
    for i in range(len(complete)):
        yield put("fr", "truncated", complete[:i])
        yield query("truncated")
        yield query("truncated", "domain")
    for domain, data in bad.items():
        yield put("fr", domain, data)
        for op in ("load", "fallback", "domain"):
            yield query(domain, op)
            yield query(domain, op, n=0)
        # 失败不得写入成功缓存。
        yield put("fr", domain, mo({"hello": "retry"}))
        yield query(domain)
    # 后备文件坏时必须整体加载失败，不能仅从首个文件返回命中；成功缓存与链独立。
    yield put("fr", "memo", mo({"hello": "cached"}))
    yield put("de", "memo", b"XXXX")
    yield query("memo")
    yield query("memo", "domain")
    yield put("fr", "memo", mo({"hello": "new"}))
    yield put("de", "memo", mo({"other": "fallback"}))
    yield query("memo")
    yield query("memo", key="other")
    yield query("memo", key="other", langs=["fr"])


def oracle(root, commands):
    for command in commands:
        op, domain = command[:2]
        if op == "put":
            path = root / command[2] / "LC_MESSAGES" / (domain + ".mo")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(command[3]))
            continue
        env, languages, context, key, count = command[2:]
        for name in KEYS:
            os.environ.pop(name, None)
        os.environ.update(env)
        gettext.bindtextdomain(domain, str(root))
        try:
            if op in ("first", "all"):
                names = gettext.find(domain, str(root), languages, all=op == "all")
                if op == "first":
                    names = [names] if names else []
                yield [Path(name).parent.parent.name + "/" + domain for name in names]
                continue
            method = ("n" if count is not None else "") + ("p" if context is not None else "") + "gettext"
            args = ([] if context is None else [context]) + [key]
            if count is not None:
                args.extend([key + "s", int(count)])
            if op == "domain":
                yield getattr(gettext, "d" + method)(domain, *args)
            else:
                t = gettext.translation(domain, str(root), languages, fallback=op == "fallback")
                yield getattr(t, method)(*args)
        except struct.error:
            yield ["error", "short-structure"]
        except (OSError, ValueError, IndexError, SyntaxError, ZeroDivisionError) as exc:
            yield ["error", type(exc).__name__]


def main():
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13):
        raise RuntimeError("需要固定 CPython 3.12.13")
    commands = list(cases())
    queries = [q for q in commands if q[0] != "put"]
    # 子域拒绝是独立的本地断言，不算作官方参考通过项。
    excluded = []
    for domain, data in [
        ("encoding", mo({"key": "test"}, header="Content-Type: text/plain; charset=windows-1252\n")),
        ("work", mo({"x"*4096 + "\0plural": "\0"*9000})),
    ]:
        excluded.extend([["put", domain, "fr", base64.b64encode(data).decode()], ["outside", domain]])
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work / "Core.csproj").write_text(PROJECT, encoding="utf-8")
        (work / "Program.cs").write_text(PROBE, encoding="utf-8")
        project = ROOT / "runtime/RyuPy.Runtime/RyuPy.Runtime.csproj"
        subprocess.run(["dotnet", "build", "-c", "Release", "-nologo", "-v", "q",
                        f"-p:RuntimeProject={project}"], cwd=work, check=True, timeout=180)
        batch = b"".join(json.dumps(q).encode() + b"\n" for q in commands + excluded)
        proc = subprocess.run(["dotnet", work / "bin/Release/net10.0/RyuPy.Runtime.Tests.dll"],
                              input=batch, cwd=work, capture_output=True, timeout=60, check=True)
        if proc.stderr:
            raise AssertionError(proc.stderr)
        actual = map(json.loads, proc.stdout.splitlines())
        expected = list(oracle(work / "catalogs", commands))
        for q, got, want in zip(queries, actual, expected, strict=True):
            if got != want:
                raise AssertionError((q, got, want))
        errors = sum(isinstance(x, list) and x[:1] == ["error"] for x in expected)
        print(f"CPython 3.12.13 / private .NET: {len(queries)} queries incl. {errors} expected errors: ok")


if __name__ == "__main__":
    main()

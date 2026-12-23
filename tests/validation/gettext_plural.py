"""3.12.13 的 gettext.c2py 与私有整数解释器差分。不是 gettext/Click 通过证明。"""
import argparse
import base64
import gettext
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
NUMBERS = (-2**100, -101, -21, -5, -2, -1, 0, 1, 2, 3, 4, 5, 10, 11, 12, 14, 19, 20,
           21, 22, 25, 99, 100, 101, 1000000, 2**100 + 1)
# 用运行时已有的友元测试身份，不增加公有 API。仅输出异常发生阶段、类名和精确整数。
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
PROBE = """// 一条规则只编译一次；求值错误后仍须能对其他输入重试。
using System;
using System.Globalization;
using System.Linq;
using System.Numerics;
using System.Text;
using RyuPy.Runtime;

static string Evaluate(PyPluralRule rule, BigInteger n)
{
    try { return rule.Apply(n).ToString(CultureInfo.InvariantCulture); }
    catch (PyException ex) { return ex.PyTypeName; }
}

var numbers = args.Select(n => BigInteger.Parse(n, CultureInfo.InvariantCulture)).ToArray();
while (Console.ReadLine() is string line)
{
    string source = Encoding.UTF8.GetString(Convert.FromBase64String(line));
    PyPluralRule rule;
    try { rule = PyPluralRule.Parse(source); }
    catch (PyException ex) { Console.WriteLine("parse:" + ex.PyTypeName); continue; }
    Console.WriteLine(string.Join(",", numbers.Select(n => Evaluate(rule, n))));
}

// 本地成本限制不冒充 CPython 异常；不走到高成本分支时不得提前拒绝。
var budget = PyPluralRule.Parse("n ? n*n : 0");
if (budget.Apply(0) != 0) throw new Exception("bad zero");
try { budget.Apply(BigInteger.One << 500100); throw new Exception("unbounded integer"); }
catch (NotSupportedException) { }
"""


def catalogs(directory, excluded):
    # 只取标准 GNU 文件首条空 msgid 元数据，不读取翻译内容，不加载外部程序。
    for path in sorted(directory.glob("*/LC_MESSAGES/*.mo")):
        with path.open("rb") as stream:
            header = stream.read(20)
            if len(header) < 20 or header[:4] not in (b"\xde\x12\x04\x95", b"\x95\x04\x12\xde"):
                continue
            endian = "<" if header[0] == 0xde else ">"
            _, version, count, src, dst = struct.unpack(endian + "5I", header)
            if version >> 16 not in (0, 1) or count == 0:
                continue
            stream.seek(src)
            if stream.read(4) != bytes(4):
                continue
            stream.seek(dst)
            size, start = struct.unpack(endian + "2I", stream.read(8))
            if size > 65536:
                continue
            stream.seek(start)
            try:
                lines = stream.read(size).decode("utf-8").split("\n")
            except UnicodeDecodeError:
                excluded.append(path)
                continue
            for line in lines:
                key, sep, value = line.partition(":")
                if sep and key.strip().lower() == "plural-forms":
                    try:
                        yield value.strip().split(";")[1].split("plural=")[1]
                    except IndexError:
                        excluded.append(path)


def controls():
    # 覆盖英语、法语、波兰语、阿拉伯语等常见整数规则，另可直接抽取真实系统目录。
    yield from ("0", "n != 1", "n > 1", "(n%100==1 ? 1 : n%100==2 ? 2 : n%100==3 || n%100==4 ? 3 : 0)",
                "(n==1 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2)",
                "n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : n%100>=11 ? 4 : 5",
                "n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2",
                "n", "n*n*n", "n/3", "n%3", "n/(0-3)", "n%(0-3)", "n/(n-1)", "n%(n-2)",
                "n ? 9 : 1/0", "n && 2", "n || 2", "n || 1/0", "n && 1/0", "n?2?3:4:5",
                "n < 2 < 3", "n < 2 == 1", "n==!n<1", "n+!n", "n==!n", "!n+2", "!n==1",
                "!!n", "!!(n/0)", "01", "00099", "\t n + 1", "n\n", "n\0", "", "!", "()",
                "(n", "n)", "n ?", "n?1", "n?:2", "-1", "+1", "n | 1", "n**3", "n//2",
                "n=1", "n²", "n_1", "1abc", "n.__class__", "import os", "__import__('sys')",
                "n ? 1 : exec('')", "n and 1", "0x10", "n+2.0", "λ", "n;pass", "n#comment",
                "n+" + "0"*998, "n+" + "0"*999, "9"*1000, "!"*999+"n", "n+"*499+"n",
                "n?1:"*249+"n", "("*20+"n"+")"*20, "("*21+"n"+")"*21, "("*1000,
                "<".join(["n"]*22), "<".join(["n"]*23), "𝄞"*1000, "𝄞"*1001)
    rng = random.Random(31213)

    def expr(depth):
        if not depth or rng.random() < 0.24:
            return rng.choice(("n", "0", "1", "2", "100", "003", "7"))
        left = expr(depth-1)
        op = rng.choice("! () ? + - / * % == != <= >= < > || &&".split())
        if op == "!":
            return "!" + left
        if op == "()":
            return "(" + left + ")"
        return left + op + expr(depth-1) + (":" + expr(depth-1) if op == "?" else "")

    for _ in range(1500):
        yield expr(5)


def oracle(source):
    # 只使用固定官方实现；不把本地规则翻译器或消息样本当作参考答案。
    try:
        func = gettext.c2py(source)
    except (ValueError, SyntaxError) as exc:
        return "parse:" + type(exc).__name__
    results = []
    for n in NUMBERS:
        try:
            results.append(str(func(n)))
        except ZeroDivisionError as exc:
            results.append(type(exc).__name__)
    return ",".join(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--localedir", type=Path, help="可选可信 GNU 目录，例如 /usr/share/locale")
    args = parser.parse_args()
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13):
        raise RuntimeError("要求 CPython 3.12.13")
    excluded = []
    real = list(catalogs(args.localedir, excluded)) if args.localedir else []
    if args.localedir and not real:
        raise RuntimeError("指定目录未找到复数规则")
    if excluded:
        print(f"excluded malformed metadata: {len(excluded)}")
    expressions = list(dict.fromkeys([*controls(), *real]))
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work / "Plural.csproj").write_text(PROJECT, encoding="utf-8")
        (work / "Program.cs").write_text(PROBE, encoding="utf-8")
        project = ROOT / "runtime/RyuPy.Runtime/RyuPy.Runtime.csproj"
        subprocess.run(["dotnet", "build", "-c", "Release", "-nologo", "-v", "q",
                        f"-p:RuntimeProject={project}"], cwd=work, check=True, timeout=180)
        batch = b"".join(base64.b64encode(expr.encode()) + b"\n" for expr in expressions)
        proc = subprocess.run(["dotnet", work / "bin/Release/net10.0/RyuPy.Runtime.Tests.dll", *map(str, NUMBERS)],
                              input=batch, cwd=work, capture_output=True, timeout=90, check=True)
    if proc.stderr:
        raise AssertionError(proc.stderr)
    parse_errors = eval_errors = 0
    for source, actual in zip(expressions, proc.stdout.decode("ascii").splitlines(), strict=True):
        expected = oracle(source)
        parse_errors += expected.startswith("parse:")
        eval_errors += expected.count("ZeroDivisionError")
        if actual != expected:
            raise AssertionError((source, actual, expected))
    print(f"expected parse errors: {parse_errors}; expected divisions by zero: {eval_errors}")
    print(f"CPython 3.12.13 / .NET: {len(expressions)} rules, {len(NUMBERS)} integers;"
          f" {len(real)} catalog expressions ({len(set(real))} unique): ok")


if __name__ == "__main__":
    main()

"""纯函数差分，不是 stdlib 注册、Click 项目通过或打包通过证明。"""
import encodings.aliases
import gettext
import locale
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "runtime/RyuPy.Runtime"
PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <OutputType>Exe</OutputType>
    <Nullable>enable</Nullable>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
    <InvariantGlobalization>true</InvariantGlobalization>
  </PropertyGroup>
</Project>
"""
# 用十六进制传递 UTF-16 码元，保留换行、空串、NUL 和孤立代理码元，不依赖主机文本编码。
PROBE = """// 仅测试未对 Python 公开的地区名纯函数。
using System;
using System.Linq;
using System.Runtime.InteropServices;
using RyuPy.Runtime;

static string Encode(string name) => Convert.ToHexString(MemoryMarshal.AsBytes(name.AsSpan()));
while (Console.ReadLine() is string line)
{
    string name = new(MemoryMarshal.Cast<byte, char>(Convert.FromHexString(line).AsSpan()));
    string full = PyLocaleNames.Normalize(name);
    var variants = PyLocaleNames.Expand(name);
    Console.WriteLine(Encode(full) + ":" + string.Join(",", variants.Select(Encode)));
}
"""


def samples():
    yield from ("", ".", "@", "_", "_.@", "C", "C.UTF-8", "C.UTF8", "POSIX", "POSIX.UTF-8",
                "C@euro", "de_DE@euro", "fr:latin1@euro", "fr.utf_8@euro", "de_DE:UTF-8:extra",
                "en_US..UTF8", "sr_RS@latin", "sr@latn", "sr_RS.UTF-8@latn", "sh@wrong",
                "sh.new@wrong", "sh.new@LATIN", "en_US.UTF-8@a@b", "EN_US.unknown++codec",
                "en_US.☃-ü-A", "en_US.a-漢--b", "en_US.a-𝟙$B", "x_X.✨@雪", "FRANÇAIS", "BOKMÅL",
                "fr@ΟΣ", "fr@ΟΣΑ", "fr@Ο\u0301Σ\u0301", "fr@İ", "fr@𐐀", "fr@\ud800",
                "en_US@x\0Z", "\n", "x-Unknown::Ü@É", "de_DE.@euro", "en_US.!@euro")
    for key, value in sorted(locale.locale_alias.items()):
        for name in (key, key.upper(), key.swapcase(), value, key.replace(".", ":")):
            yield name
            yield name + "@euro"
            yield name + "@LaTiN"
            yield name + ".utf_8"
            yield name + ":x-y@TeSt"
    for table in (locale.locale_encoding_alias, encodings.aliases.aliases):
        for key, value in sorted(table.items()):
            for code in (key, key.upper(), key.replace("_", "-"), value):
                yield "de_DE." + code
                yield "be:" + code + "@latin"
                yield "fr_FR." + code + "@euro"
    rng = random.Random(31213)
    alphabet = "axEéKİΣα\U00010400\U0001d7cf₀汉Ω\u0300 9_\t\n.@:-!+/\0\ud800"
    for _ in range(2000):
        yield rng.choice(("fr.", "fr@", "C.", "zh_cn@", "UNKNOWN.", "x")) + "".join(
            rng.choices(alphabet, k=rng.randrange(20)))


def encode(name):
    return name.encode("utf-16-le" if sys.byteorder == "little" else "utf-16-be",
                       errors="surrogatepass").hex().upper().encode("ascii")


def main():
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13):
        raise RuntimeError("需要 CPython 3.12.13")
    subprocess.run([sys.executable, "-IS", ROOT / "tests/generate_locale_data.py", "--check"], check=True)
    names = list(dict.fromkeys(samples()))
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        for stem in ("PyLocaleNames", "PyLocaleAliases", "PyLocaleLowerData", "PyTextAlnum", "PyRegexUnicodeData"):
            shutil.copyfile(RUNTIME / f"{stem}.cs", work / f"{stem}.cs")
        (work / "Names.csproj").write_text(PROJECT, encoding="utf-8")
        (work / "Program.cs").write_text(PROBE, encoding="utf-8")
        subprocess.run(["dotnet", "build", "-c", "Release", "-nologo", "-v", "q"], cwd=work,
                       timeout=120, check=True)
        result = subprocess.run(["dotnet", work / "bin/Release/net10.0/Names.dll"], cwd=work,
                                input=b"".join(encode(n) + b"\n" for n in names),
                                capture_output=True, timeout=60, check=True)
    if result.stderr:
        raise AssertionError(result.stderr)
    for name, actual in zip(names, result.stdout.splitlines(), strict=True):
        expected = encode(locale.normalize(name)) + b":" + b",".join(map(encode, gettext._expand_lang(name)))
        if actual != expected:
            raise AssertionError((ascii(name), actual, expected))
    print(f"CPython 3.12.13 / .NET: {len(names)} names + ordered variants: ok")


if __name__ == "__main__":
    main()

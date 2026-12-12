"""Linux x64：以 msgfmt 真目录对照 CPython，再删除源和输入，仅运行移动后的 NativeAOT 成品。"""
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

JIT = runpy.run_path(str(Path(__file__).with_name("gettext_native.py")))
MO, SOURCE, KEYS = (JIT[name] for name in ("MO", "SOURCE", "KEYS"))
PO = r'''msgid ""
msgstr ""
"Language: fr\n"
"Content-Type: text/plain; charset=UTF-8\n"
"Plural-Forms: nplurals=2; plural=(n > 1);\n"

msgid "hello"
msgstr "bonjour"

msgctxt "menu"
msgid "hello"
msgstr "salut"

msgid "file"
msgid_plural "files"
msgstr[0] "fichier"
msgstr[1] "fichiers"

msgctxt "menu"
msgid "file"
msgid_plural "files"
msgstr[0] "fiche"
msgstr[1] "fiches"
'''


def read_product(product):
    if {p.name for p in product.iterdir()} != {"entry", "internal"}:
        raise AssertionError("发布目录不规范")
    for path in product.rglob("*"):
        if path.is_symlink() or path.suffix in {".py", ".pyc", ".mo"} or path.name.startswith("libpython"):
            raise AssertionError(path)
    internal = product / "internal"
    layout = json.loads((internal / ".ryupy-layout.json").read_bytes())
    manifest = json.loads((internal / "ryupy-artifact.json").read_bytes())
    if (layout["payload_mode"], layout["entry_kind"], layout["entry"]) != ("canonical-v1", "native_aot", "entry"):
        raise AssertionError(layout)
    if manifest["kind"] != "ryupy-native-aot-artifact" or manifest["target"]["rid"] != "linux-x64":
        raise AssertionError(manifest["kind"])
    binary = product / "entry"
    with binary.open("rb") as stream:
        header = stream.read(20)
        if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
            raise AssertionError("不是 Linux x64 ELF")
        stream.seek(0)
        print("NativeAOT", product.name, "sha256", file_digest(stream, "sha256").hexdigest())
    return binary


def prepare(work, shadow):
    prefix = work / "oracle"
    (prefix / "lib").mkdir(parents=True)
    (prefix / "lib/python3.12").symlink_to(Path(sys.base_prefix) / "lib/python3.12", target_is_directory=True)
    entry = work / "entry.py"
    if shadow:
        (work / "gettext.py").write_text("def gettext(name):\n    return 'local:' + name\n", encoding="utf-8")
        entry.write_text('from gettext import gettext\nprint(gettext("hello"))\n', encoding="utf-8")
        return [("fr", b"local:hello")], []
    entry.write_text(SOURCE, encoding="utf-8")
    fr = subprocess.run(["msgfmt", "--check-format", "-o", "-", "-"], cwd=work, input=PO.encode(),
                        timeout=30, stdout=subprocess.PIPE, check=True).stdout
    print("msgfmt fr sha256", sha256(fr).hexdigest())
    rows = []
    for lang, domain, data in [
        ("fr", "messages", fr),
        ("de", "messages", MO({"hello": "hallo", "second": "zweite", "file\0files": "Datei\0Dateien"}, endian=">")),
        ("fr", "other", MO({"hello": "autre", "file\0files": "un\0plusieurs"})),
    ]:
        path = prefix / "share/locale" / lang / "LC_MESSAGES" / (domain + ".mo")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
        rows.append(dict(language=lang, domain=domain, mo_hex=data.hex()))
    request = work / "locale.json"
    request.write_text(json.dumps(dict(schema_version=1, owner="__main__", catalogs=rows)), encoding="utf-8")
    return [("fr_FR.UTF-8:de", b"bonjour"), ("de", b"hallo"), ("C:fr", b"hello")], ["--native-locales", request]


def oracle(work, cwd, cases):
    results = []
    for language, first in cases:
        env = {k: v for k, v in os.environ.items() if k not in KEYS and not k.startswith("PYTHON")}
        env.update(LANGUAGE=language, LANG="C.UTF-8")
        cp = subprocess.run([sys.executable, "-S", "-B", work / "entry.py"], cwd=cwd, timeout=30,
                            env=dict(env, PYTHONHOME=str(work / "oracle"), PYTHONIOENCODING="utf-8"),
                            check=True, capture_output=True)
        if cp.stderr or cp.stdout.splitlines()[0] != first:
            raise AssertionError((cp.stdout, cp.stderr))
        if first == b"bonjour" and cp.stdout.splitlines()[2:10] != [
            b"salut", b"fiches", b"fichier", b"fichier", b"fichiers", b"autre", b"plusieurs", b"zweite"
        ]:
            raise AssertionError(cp.stdout)
        results.append((env, cp.stdout))
    return results


def main():
    if sys.platform != "linux" or sys.version_info[:3] != (3, 12, 13) or sys.implementation.name != "cpython":
        raise RuntimeError("需要 Linux CPython 3.12.13")
    cli = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cwd = root / "外部 cwd"
        cwd.mkdir()
        # 冒名目录既不能替代打包目录，也不应覆盖用户的本地模块。
        decoy = cwd / "share/locale/fr/LC_MESSAGES/messages.mo"
        decoy.parent.mkdir(parents=True)
        decoy.write_bytes(MO({"hello": "decoy"}))
        for label in ("catalog", "shadow"):
            work = root / "buildcase"
            work.mkdir()
            cases, options = prepare(work, label == "shadow")
            expected = oracle(work, cwd, cases)
            out = work / "out"
            subprocess.run([cli, "--native", "build", work / "entry.py", "--aot", "-o", out, *options],
                           cwd=work, check=True, timeout=720)
            product = (out / "entry.dist").rename(root / ("移动 后-" + label))
            shutil.rmtree(work)
            binary = read_product(product)
            for env, stdout in expected:
                native = subprocess.run([binary], cwd=cwd, timeout=30, capture_output=True,
                                        env=dict(env, PYTHONHOME=str(cwd), PYTHONPATH=str(cwd)))
                if native.returncode or native.stderr or native.stdout != stdout:
                    raise AssertionError((label, env["LANGUAGE"], native.returncode, native.stdout, stdout, native.stderr))
            print(label, len(expected), "CPython/relocated NativeAOT: ok")


if __name__ == "__main__":
    main()

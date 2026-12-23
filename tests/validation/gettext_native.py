"""固定 CPython 与纯原生发布目录差分；临时前缀只用测试生成的 GNU .mo。"""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
MO = runpy.run_path(str(Path(__file__).with_name("gettext_core.py")))["mo"]
SOURCE = '''import os
import gettext
from gettext import gettext as _, ngettext
print(_("hello"))
print(gettext.gettext(message="empty"))
print(gettext.pgettext("menu", "hello"))
print(gettext.npgettext("menu", "file", "files", 3))
print(ngettext("file", "files", 0))
print(ngettext("file", "files", 1))
print(ngettext("file", "files", 4))
print(gettext.dgettext("other", "hello"))
print(gettext.dngettext("other", "file", "files", 0))
print(_("second"))
os.environ["LANGUAGE"] = "de"
print(_("hello"))
print(ngettext(msgid1="file", msgid2="files", n=0))
os.environ["LANGUAGE"] = "fr"
print(_("hello"))
os.environ["LANGUAGE"] = "C"
print(_("hello"))
'''
KEYS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")


def run(args, cwd, env=None, fail=False):
    p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=90)
    if (p.returncode == 0) == fail:
        raise AssertionError((args, p.returncode, p.stdout, p.stderr))
    return p


def main():
    if sys.platform != "linux" or sys.version_info[:3] != (3, 12, 13) or sys.implementation.name != "cpython":
        raise RuntimeError("需要 Linux CPython 3.12.13")
    cli = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        catalogs = [
            ("fr", "messages", MO({"hello": "bonjour", "empty": "", "menu\4hello": "salut",
                                   "file\0files": "fichier\0fichiers",
                                   "menu\4file\0files": "fiche\0fiches"}, plural="n > 1")),
            ("de", "messages", MO({"hello": "hallo", "second": "zweite",
                                   "file\0files": "Datei\0Dateien"}, endian=">")),
            ("fr", "other", MO({"hello": "autre", "file\0files": "un\0plusieurs"})),
        ]
        prefix = root / "oracle"
        (prefix / "lib").mkdir(parents=True)
        (prefix / "lib/python3.12").symlink_to(Path(sys.base_prefix) / "lib/python3.12", target_is_directory=True)
        request = root / "locale.json"
        source = root / "entry.py"
        drift = root / "外部 cwd"
        drift.mkdir()

        def deploy(language, domain, data):
            f = prefix / "share/locale" / language / "LC_MESSAGES" / (domain + ".mo")
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_bytes(data)

        def compile_case(label, text, records, owner="__main__", fail=False):
            source.write_text(text, encoding="utf-8")
            target = root / ("out-" + label)
            command = [cli, "--native", "build", source, "--out-dir", target]
            if records is not None:
                rows = [dict(language=lang, domain=domain, mo_hex=data.hex()) for lang, domain, data in records]
                request.write_text(json.dumps(dict(schema_version=1, owner=owner, catalogs=rows)), encoding="utf-8")
                command.extend(["--native-locales", request])
            result = run(command, root, fail=fail)
            if request.exists():
                request.unlink()
            if fail:
                if (target / "entry").exists() or (target / "internal/entry.dll").exists():
                    raise AssertionError("错误声明仍产生可执行文件")
                return result.stderr
            return target.rename(root / ("移动 后-" + label))

        def compare(target, langs):
            env = {k: v for k, v in os.environ.items() if k not in KEYS and not k.startswith("PYTHON")}
            env.update(dict(zip(KEYS, langs)))
            cp = run([sys.executable, "-S", "-P", "-B", source], drift,
                     dict(env, PYTHONHOME=str(prefix), PYTHONIOENCODING="utf-8"))
            actual = run([target / "entry"], drift, env)
            if actual.stdout != cp.stdout or actual.stderr != cp.stderr:
                raise AssertionError((langs, actual.stdout, cp.stdout, actual.stderr, cp.stderr))
            return actual.stdout

        for label, rows in [("absent", None), ("present", catalogs)]:
            for row in rows or []:
                deploy(*row)
            target = compile_case(label, SOURCE, rows)
            for parent in (drift, target):
                decoy = parent / "share/locale/fr/LC_MESSAGES/messages.mo"
                decoy.parent.mkdir(exist_ok=True, parents=True)
                decoy.write_bytes(MO({"hello": "ambient"}))
            for langs in [("fr:de",), ("", "de", "fr"), ("", "", "fr"), ("", "", "", "de"),
                          ("C",), ("POSIX:fr",), ("C.UTF-8:de",), ("zz:de",)]:
                compare(target, langs)
        for label, data, kind in [("version", MO({}, version=2 << 16), None),
                                  ("expr", MO({}, plural="n $ 2"), "ValueError"),
                                  ("unicode", MO({"hello": "bad"}).replace(b"bad\0", b"\xffad\0"), "UnicodeDecodeError"),
                                  ("division", MO({}, plural="n/0"), "ZeroDivisionError")]:
            deploy("fr", "messages", data)
            body = 'from gettext import gettext\n'
            if kind is None:
                body += 'print(gettext("hello"))\n'
            else:
                body += f'try:\n    print(gettext("hello"))\nexcept {kind}:\n    print("{kind}")\n'
            got = compare(compile_case(label, body, [("fr", "messages", data)]), ("fr",))
            if got.strip().decode() != (kind or "hello"):
                raise AssertionError(got)
        # 穿过单条 64 KiB 的消息和 #US 长字符串边界，且多个目录必须是完整快照。
        large = MO({"hello": "t" * 66000})
        deploy("fr", "messages", large)
        target = compile_case("large", 'from gettext import gettext\nprint(len(gettext("hello")))\n',
                              [("fr", "messages", large)])
        if compare(target, ("fr",)).strip() != b"66000":
            raise AssertionError("大目录截断")
        compile_case("over-budget", SOURCE, [("fr", "messages", MO({"hello": "x" * (1024*1024)}))], fail=True)
        too_many = [(f"xx_{i}", "messages", catalogs[0][2]) for i in range(65)]
        compile_case("too-many", SOURCE, too_many, fail=True)
        compile_case("wrong", SOURCE, catalogs, owner="missing", fail=True)
        compile_case("duplicate", SOURCE, catalogs * 2, fail=True)
        compile_case("path", SOURCE, [("../../fr", "messages", catalogs[0][2])], fail=True)
        compile_case("magic", SOURCE, [("fr", "messages", b"XXXX")], fail=True)
        compile_case("unused", "print(1)\n", catalogs, fail=True)
        local = root / "gettext.py"
        local.write_text("def gettext(name):\n    return 'local'\n", encoding="utf-8")
        script = 'from gettext import gettext\nprint(gettext("hello"))\n'
        compile_case("shadow-reject", script, catalogs, fail=True)
        target = compile_case("shadow", script, None)
        if run([target / "entry"], drift).stdout.strip() != b"local":
            raise AssertionError("本地 gettext.py 未优先")
        print("native gettext: 21 CPython/JIT comparisons; 8 compile rejects; 1 source precedence: ok")


if __name__ == "__main__":
    main()

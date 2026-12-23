"""Linux x64：离线检查冻结集查询、原版 tomli 和中文路径搬迁，独立于固定项目分母。

python3 check.py CLI CPYTHON_3_9_25 CPYTHON_3_12_13 SDIST_DIR
SDIST_DIR 中应有三个官方源码包，文件名为下列名称加 .tar.gz。
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

SDISTS = {
    "Markdown-3.5.2": "e1ac7b3dc550ee80e602e71c1d168002f062e49f1b11e26a36264dafd4df2ef8",
    "tomli-2.0.1": "de526c12914f0c550d15924c62d72abc48d6fe7364aa87328337a31007fe8a4f",
    "tabulate-0.9.0": "0095b12bf5966de529c0feb1fa08671671b3368eec77d7ef7ab114be2c068b3c",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fixtures(archives, work):
    # 仅读取固定成员，不解包任意路径；TOML 文本保持原样嵌入调用者，解析包不改动。
    (work / "tomli").mkdir()
    (work / "probe.py").write_bytes(Path(__file__).with_name("probe.py").read_bytes())
    for name, expected in SDISTS.items():
        archive = archives / (name + ".tar.gz")
        assert digest(archive.read_bytes()) == expected, name
        with tarfile.open(archive) as package:
            doc = package.extractfile(name + "/pyproject.toml").read().decode("utf-8")
            if name == "tomli-2.0.1":
                for module in ("__init__", "_parser", "_re", "_types"):
                    path = "tomli/" + module + ".py"
                    (work / path).write_bytes(package.extractfile(name + "/src/" + path).read())
            label = name.split("-")[0].lower() + "_test"
            (work / (label + ".py")).write_text(
                f"import tomli\nprint(repr(tomli.loads({doc!r})))\n", encoding="utf-8")


def run(command, cwd, env=None):
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, timeout=120)
    if result.returncode or result.stderr:
        raise RuntimeError((command, result.returncode, result.stderr[:1200]))
    return result.stdout


def main(cli, py39, py312, archives):
    if not __debug__:
        raise RuntimeError("不能禁用校验断言")
    with TemporaryDirectory(prefix="frozen-") as base:
        dest = Path(base) / "搬迁 目标"
        dest.mkdir()
        expected = {}
        with TemporaryDirectory(dir=base) as stage:
            work = Path(stage)
            fixtures(archives, work)
            for entry in sorted(work.glob("*.py")):
                key = entry.stem
                for py, version in ((py39, (3, 9, 25)), (py312, (3, 12, 13))):
                    script = (f"import sys;assert sys.version_info[:3] == {version};"
                              "sys.path.insert(0,'.');exec(open(sys.argv[1],'rb').read())")
                    output = run([py, "-IBS", "-c", script, entry.name], work)
                    assert expected.setdefault(key, output) == output, key
                out = work / "build" / key
                subprocess.run([cli, "build", "--native", entry, "-o", out], cwd=work,
                               check=True, timeout=180)
                internal = out / "internal"
                plan = json.loads((internal / (key + ".source-plan.json")).read_bytes())
                if key != "probe":
                    for name in ("tomli", "tomli._parser", "tomli._re", "tomli._types"):
                        source = plan["modules"][name]
                        assert source["provider"] == "user_source" and source["status"] == "source_selected"
                assert not any("cpython" in p.name.lower() or "libpython" in p.name.lower()
                               for p in out.rglob("*"))
                out.rename(dest / key)
        assert not work.exists()
        env = {"PATH": "", "PYTHONPATH": "/invalid", "PYTHONHOME": "/invalid",
               "DOTNET_ROOT": os.environ["DOTNET_ROOT"], "LANG": "C.UTF-8"}
        for key, output in expected.items():
            actual = run([dest / key / key], dest, env)
            assert actual == output, key
            print(key, len(actual), digest(actual))


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))

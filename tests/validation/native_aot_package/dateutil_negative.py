"""固定 dateutil 的原始源码负例；不是默认 20 项入口，也不算一次成功的包发布。"""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen


def check(cli):
    lock = Path(__file__).resolve().parents[2] / "aot/wcwidth_ci/project-source-recovery.json"
    records = json.loads(lock.read_text(encoding="utf-8"))["packages"]
    row, = [r for r in records if r["package"] == "python-dateutil"]
    expected = "37dd54208da7e1cd875388217d5e00ebd4179249f90fb72437e91a35459a0ad3"
    if (row["version"] != "2.9.0.post0" or row["sha256"] != expected
            or not row["url"].startswith("https://files.pythonhosted.org/packages/")):
        raise RuntimeError("dateutil 锁源改变")
    with urlopen(row["url"], timeout=45) as response:
        raw = response.read(2 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise RuntimeError("dateutil 归档摘要不一致")
    with tempfile.TemporaryDirectory(prefix="package-dateutil-negative-") as tmp:
        root = Path(tmp)
        package = root / "dateutil"
        package.mkdir()
        # 只写三个原始文件，不执行安装脚本；入口只触达包初始化、版本和延迟 easter。
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
            for name in ["__init__.py", "_version.py", "easter.py"]:
                member = tar.getmember("python-dateutil-2.9.0.post0/src/dateutil/" + name)
                if not member.isfile() or member.size > 65536:
                    raise RuntimeError(member.name)
                content = tar.extractfile(member).read()
                (package / name).write_bytes(content)
                print(name, hashlib.sha256(content).hexdigest())
        (root / "main.py").write_text(
            "import dateutil\nprint(dateutil.__version__)\nprint(dateutil.easter.easter(2024))\n",
            encoding="utf-8",
        )
        oracle = subprocess.run(
            [sys.executable, "-EBS", "main.py"], cwd=root, capture_output=True, timeout=30, check=True
        )
        if oracle.stdout != b"2.9.0.post0\n2024-03-31\n" or oracle.stderr:
            raise RuntimeError((oracle.stdout, oracle.stderr))
        print("CPython", oracle.stdout, flush=True)
        # easter 是 __getattr__ 经 importlib 延迟选择的模块，不将它伪造为静态硬边。
        names = ["dateutil", "dateutil._version"]
        files = [{"module": name, "files": []} for name in names]
        (root / "resources.json").write_text(
            json.dumps({"schema_version": 1, "modules": files}), encoding="utf-8"
        )
        result = subprocess.run(
            [cli, "--native", "--native-aot-package", "--instance-module", "dateutil",
             "build", "main.py", "--resources", "resources.json", "--aot", "-o", "out"],
            cwd=root, capture_output=True, timeout=180,
        )
        error = result.stderr.decode("utf-8", "replace")
        if (result.returncode != 1 or "E0100" not in error or "急切推导式的frame环境继承" not in error
                or (root / "out/main.dist/main").exists()):
            raise RuntimeError((result.returncode, error[-3000:]))
        print("dateutil 原样片段按预期被拒，未计为兼容", error[:1400])


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(strict=True))

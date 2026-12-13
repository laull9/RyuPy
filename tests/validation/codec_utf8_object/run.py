"""临时 runtime 实接对象层；不对外注册 lookup。参数为 CPython 3.9.25 的路径。"""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from overlay import build_tree, HERE


def run(command, cwd):
    result = subprocess.run(command, cwd=cwd, capture_output=True, check=True, timeout=30,
                            env={**os.environ, "LC_ALL": "C.UTF-8"})
    if not result.stdout or result.stderr:
        raise ValueError(result.stderr[:300])
    return result.stdout


def main():
    if sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13):
        raise ValueError("start with CPython 3.12.13")
    with tempfile.TemporaryDirectory() as directory:
        project = build_tree(Path(directory))
        streams = []
        for executable, version in ((Path(sys.argv[1]).resolve(), "3.9.25"), (sys.executable, "3.12.13")):
            if run([executable, "-EBS", "-c", "import sys;print(sys.version.split()[0])"], project) != (version + "\n").encode():
                raise ValueError(version)
            streams.append(run([executable, "-EBS", HERE / "reference.py"], project))
        if streams[0] != streams[1]:
            raise ValueError("CPython results differ")
        subprocess.run(["dotnet", "build", "-c", "Release", "-p:UseSharedCompilation=false",
                        "-p:NuGetAudit=false"], cwd=project, check=True, timeout=180)
        actual = run(["dotnet", project / "bin/Release/net10.0/RyuPy.Runtime.Tests.dll"], project)
        # CPython 成功的两个范围外请求在原型中必须明确拒绝，不计入匹配。
        refused = b"NotImplementedError:private UTF-8 prototype requires strict errors\nNotImplementedError:firstline\n"
        expected = streams[0] + refused
        if actual != expected:
            for i, pair in enumerate(zip(expected.splitlines(), actual.splitlines())):
                if pair[0] != pair[1]:
                    raise ValueError((i, pair))
            raise ValueError((len(expected), len(actual)))
        print(len(streams[0].splitlines()), len(streams[0]), sha256(streams[0]).hexdigest(), "two exclusions")


if __name__ == "__main__":
    main()

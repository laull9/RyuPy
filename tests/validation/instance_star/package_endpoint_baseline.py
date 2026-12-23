"""包星号与 globals 未获普通端点实验的授权；同图对照不应偷换成来源未发现。"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

def run(args, cwd):
    p = subprocess.run(list(map(str, args)), cwd=cwd, capture_output=True, timeout=60)
    return p.returncode,p.stdout,p.stderr

def main(cli,cp39,cp312):
    src=Path(__file__).resolve().parents[2]/"fixtures/native_star_membership"
    previous=None
    with tempfile.TemporaryDirectory(prefix="ryupy-package-endpoint-") as tmp:
        root=Path(tmp)
        for anchor in [False, True]:
            dest=root/str(anchor)
            shutil.copytree(src,dest,ignore=shutil.ignore_patterns("__pycache__"))
            entry=dest/"entry.py"
            if anchor:
                # 锚点只入编译静态图；不能修改 oracle 或包初始化的实际顺序。
                entry.write_text("if False:\n    import uno.exports\n"+entry.read_text())
            a=run([cp39,"-BS",entry],root)
            b=run([cp312,"-BS",entry],root)
            assert a==b and a[0]==0 and not a[2] and a[1],(a,b)
            if previous is not None:
                assert a==previous,(a,previous)
            previous=a
            default=run([cli,"--native","run",entry],root)
            assert default[0]!=0 and not default[1] and b"E0100" in default[2] and b"globals" in default[2], default
            pair=run([cli,"--native","--experimental-ordinary-star","--instance-module","uno","--instance-module","uno.exports","run",entry],root)
            expected="星号端点不是唯一普通原生实例" if anchor else "不在实际源码依赖图中"
            assert pair[0]!=0 and not pair[1] and expected.encode() in pair[2], pair
            print("graph" if anchor else "original", "matched CPython; ordinary pilot correctly refused")
    print(previous[1].decode(), end="")

if __name__=="__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))

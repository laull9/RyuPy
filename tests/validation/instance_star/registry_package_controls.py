"""使用实际搜索根、已缓存别名与未知叶子作负对照。保守拒绝不等同 CPython 成功。"""
import shutil
import tempfile
from pathlib import Path

def controls(cli,refs,fixtures,run):
    for kind in ("canonical","namespace","owner","unregistered"):
        package=kind in ("namespace","unregistered")
        case,endpoint=("native_star_registry_package","atlas") if package else ("native_star_registry_alias","relay")
        with tempfile.TemporaryDirectory(prefix="ryupy-registry-proof-") as tmp:
            root=Path(tmp);src=root/"src";shutil.copytree(fixtures/case,src,ignore=shutil.ignore_patterns("__pycache__"))
            entry=src/"entry.py"
            if kind=="namespace":
                (src/"urllib").mkdir()
                expected="同名搜索候选".encode()
            elif kind=="canonical":
                (src/"posixpath.py").write_text("from genericpath import *\ndef join(a,b): return a+'/'+b\n")
                expected=b"canonical alias source competes"
            elif kind=="owner":
                expected=b"changed published alias"
            else:
                f=src/"atlas/a.py";f.write_text(f.read_text().replace("collections.abc","xml.sax"))
                expected=b"not a declared package member or alias"
            entry.write_text(("import os\nos.path=None\n" if kind=="owner" else "")+"import "+endpoint+"\nprint('ready')\n")
            cp=[run([p,"-BS",entry],root) for p in refs]
            if kind=="unregistered":
                assert all(a[0]!=0 and not a[1] and b"ImportError" in a[2] for a in cp),cp
            elif kind=="canonical":
                # CP3.9 加载真实同名文件；CP3.12 已冻结规范模块，均不冒领。
                assert cp[0][0]!=0 and not cp[0][1] and b"curdir" in cp[0][2] and cp[1]==(0,b"ready\n",b""),cp
            else:assert cp==[(0,b"ready\n",b"")]*2,(kind,cp)
            result=run([cli,"--native","--experimental-origin-registry",endpoint,"run",entry],root)
            assert result[0]!=0 and not result[1] and expected in result[2],(kind,result)
            print("REGISTRY_REFUSED",kind,flush=True)

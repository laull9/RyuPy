"""普通局部推导、未证明的可调用/属性/下标或非新注册模式不能借同名目标开放。"""
from pathlib import Path
import tempfile
import shutil

def controls(cli,refs,fixtures,run):
    for kind in ("factory","subscript","unissued","same-object","missing"):
        with tempfile.TemporaryDirectory(prefix="module-values-") as tmp:
            root=Path(tmp);src=root/"src"
            shutil.copytree(fixtures/"native_origin_value_chain",src,ignore=shutil.ignore_patterns("__pycache__"))
            f=src/"larch/__init__.py";entry=src/"entry.py";s=f.read_text();entry.write_text("import larch\nprint('ready')\n")
            change={"factory":"first = second = list(source)","subscript":"first = second = source[0]","unissued":"local=17\nfirst = second = local","same-object":"empty=None\nfirst = second = empty","missing":"from .seed import *\nfirst = second = absent"}[kind]
            f.write_text(s.replace("first = second = source",change))
            ref=[run([p,"-BS",entry],root) for p in refs]
            if kind=="missing":assert all(v[0]!=0 and not v[1] and b"NameError" in v[2] for v in ref),(kind,ref)
            else:assert ref==[(0,b"ready\n",b"")]*2,(kind,ref)
            got=run([cli,"--native","--experimental-origin-values","larch","run",entry],root)
            assert got[0]!=0 and not got[1],(kind,got)
            if kind=="missing":assert b"NameError" in got[2] and b"absent" in got[2],got
            elif kind=="same-object":assert b"stale" in got[2],got
            else:assert "效果未证明".encode() in got[2] or "尚无明确".encode() in got[2],got
            print("MODULE_VALUE_CONTROL",kind,flush=True)

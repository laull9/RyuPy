"""目录竞争、只有静态声明、普通源码环和未签发的已有值均不能假装为真实自包子发现。"""
from pathlib import Path
import tempfile
import shutil

def controls(cli,refs,fixtures,run):
    for kind in ("extra-dir","extension","stub-only","self-cycle","unproven-binding"):
        with tempfile.TemporaryDirectory(prefix="self-fromlist-") as tmp:
            root=Path(tmp);src=root/"src";shutil.copytree(fixtures/"native_star_self_children",src,ignore=shutil.ignore_patterns("__pycache__"))
            package=src/"shipyard"; entry=src/"entry.py";entry.write_text("import shipyard\nprint('ready')\n")
            if kind=="extra-dir":(package/"dock").mkdir()
            elif kind=="extension":(package/"dock.abi3.so").write_bytes(b"")
            elif kind=="stub-only":(package/"dock.py").rename(package/"dock.pyi")
            elif kind=="self-cycle":(package/"dock.py").write_text("from .dock import describe\n")
            else:
                f=package/"__init__.py";f.write_text("dock=None\n"+f.read_text())
            ref=[run([p,"-BS",entry],root) for p in refs]
            if kind in ("extension","stub-only","self-cycle"):assert all(a[0]!=0 and not a[1] for a in ref),(kind,ref)
            else:assert ref==[(0,b"ready\n",b"")]*2,(kind,ref)
            got=run([cli,"--native","--experimental-qualified-origins","shipyard","run",entry],root)
            assert got[0]!=0 and not got[1],(kind,got)
            reason={"extra-dir":"其他运行时搜索候选","extension":"其他运行时搜索候选","stub-only":"无唯一已编译硬源","self-cycle":"普通回边","unproven-binding":"shadowed self fromlist member"}[kind]
            assert reason.encode() in got[2],(kind,got)
            print("SELF_FROMLIST_REFUSED",kind,flush=True)

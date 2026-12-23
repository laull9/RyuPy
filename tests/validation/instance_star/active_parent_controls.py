"""子模块只允许已验证的物理来源；单凭正在执行祖先或现有缓存不能授权搜索。"""
from pathlib import Path
import tempfile
import shutil

def controls(cli,refs,fixtures,run):
    for kind in ("extra-dir","extension","stub-only","cycle","no-publication"):
        with tempfile.TemporaryDirectory(prefix="ancestor-fromlist-") as tmp:
            root=Path(tmp); src=root/"src"
            shutil.copytree(fixtures/"native_star_parent_children",src,ignore=shutil.ignore_patterns("__pycache__"))
            pkg=src/"plaza"; entry=src/"entry.py"; entry.write_text("import plaza\nprint('ready')\n")
            if kind=="extra-dir":(pkg/"first").mkdir()
            elif kind=="extension":(pkg/"first.abi3.so").write_bytes(b"")
            elif kind=="stub-only":(pkg/"first.py").rename(pkg/"first.pyi")
            elif kind=="cycle":(pkg/"first.py").write_text("from .hall.reader import sample\n")
            else:
                f=pkg/"__init__.py";f.write_text("unissued=9\n"+f.read_text())
                r=pkg/"hall/reader.py";r.write_text(r.read_text().replace("held as watched","unissued as watched"))
            ref=[run([p,"-BS",entry],root) for p in refs]
            if kind in ("extension","stub-only","cycle"):assert all(v[0]!=0 and not v[1] for v in ref),(kind,ref)
            else:assert ref==[(0,b"ready\n",b"")]*2,(kind,ref)
            got=run([cli,"--native","--experimental-origin-parents","plaza","run",entry],root)
            assert got[0]!=0 and not got[1],(kind,got)
            reason={"extra-dir":"其他运行时搜索候选","extension":"其他运行时搜索候选","stub-only":"既无先行发布","cycle":"环","no-publication":"既无先行发布"}[kind]
            assert reason.encode() in got[2] or (kind=="cycle" and "普通回边".encode() in got[2]),(kind,got)
            print("ACTIVE_PARENT_REFUSED",kind,flush=True)

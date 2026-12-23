"""CPython 成功但显式闭域有意拒绝的条件；不把拒绝计为行为等价。"""
from pathlib import Path
import shutil
import tempfile
def controls(cli,refs,fixtures,run):
    for kind,suffix in (("uncertified",""),("endpoint","from .version import *"),("active","import workshop.deck"),
                        ("caught","try:\n import workshop.deck\nexcept Exception:\n pass"),("shadow","deck=17")):
        with tempfile.TemporaryDirectory(prefix="ryupy-lineage-control-") as tmp:
            root=Path(tmp);src=root/"source";shutil.copytree(fixtures/"native_star_lineage_hooks",src,ignore=shutil.ignore_patterns("__pycache__"))
            init=src/"workshop/__init__.py";text=init.read_text()
            if kind=="uncertified":text=text.replace("return globals()","return 1")
            init.write_text(text+"\n"+suffix+"\n")
            entry=src/"entry.py";entry.write_text("import workshop.deck\nprint('ready')\n")
            assert [run([cp,"-BS",entry],root) for cp in refs]==[(0,b"ready\n",b"")]*2
            got=run([cli,"--native","--experimental-origin-lineage","workshop.deck","run",entry],root)
            reason=("结构祖先未经独立".encode() if kind in ("uncertified","endpoint") else
                    b"shadowed structural root attachment" if kind=="shadow" else b"incomplete structural ancestor transaction")
            assert got[0]!=0 and not got[1] and reason in got[2],(kind,got)
            print("LINEAGE_REFUSED",kind,flush=True)

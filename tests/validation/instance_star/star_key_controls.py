"""只能消费真实写入回执，不能凭已有同名键、隐式子发现或源模块的额外属性授予父读。"""
from pathlib import Path
import shutil
import tempfile

def controls(cli,refs,fixtures,run):
    for kind in ("store","not_exported","sibling"):
        with tempfile.TemporaryDirectory(prefix="ryupy-star-pub-") as tmp:
            root=Path(tmp);src=root/"source";shutil.copytree(fixtures/"native_star_live_writes",src,ignore=shutil.ignore_patterns("__pycache__"))
            r=src/"loom"; parent=r/"__init__.py"; donor=r/"overlay.py"
            if kind=="sibling":
                (r/"secret.py").write_text("value=7\n")
            else:
                parent.write_text("secret=7\n"+parent.read_text())
                if kind=="not_exported":donor.write_text("secret=7\n"+donor.read_text())
            (r/"observer.py").write_text("from . import secret as saved\n__all__=['saved']\n")
            entry=src/"entry.py";entry.write_text("import loom\nprint('ready')\n")
            assert [run([cp,"-BS",entry],root) for cp in refs]==[(0,b"ready\n",b"")]*2
            res=run([cli,"--native","--experimental-qualified-origins","loom","run",entry],root)
            assert res[0]!=0 and not res[1] and b"unpublished or stale active qualified parent binding" in res[2],(kind,res)
            print("UNPROVEN_PARENT_KEY_REFUSED",kind,flush=True)

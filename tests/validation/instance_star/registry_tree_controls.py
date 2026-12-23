"""目录链不是名称白名单；源码根冲突、未声明一级、普通叶/别名伪装父包均拒绝。"""
from pathlib import Path
import tempfile
import shutil

def controls(cli,refs,fixtures,run):
    for kind in ("namespace","pyfile","unregistered","leaf-as-parent","alias-as-parent","changed-path"):
        with tempfile.TemporaryDirectory(prefix="native-registry-tree-") as tmp:
            root=Path(tmp);src=root/"src";shutil.copytree(fixtures/"native_registry_lineage_tree",src,ignore=shutil.ignore_patterns("__pycache__"))
            entry=src/"entry.py";view=src/"boreal/view.py";entry.write_text("import boreal\nprint('ready')\n")
            if kind=="namespace":(src/"xml").mkdir()
            elif kind=="pyfile":(src/"xml.py").write_text("marker=5\n")
            elif kind=="changed-path":entry.write_text("import xml\nxml.__path__.append('not-an-importable-root')\nimport boreal\nprint('ready')\n")
            else:
                name={"unregistered":"xml.not_registered.sub","leaf-as-parent":"xml.etree.ElementTree.extra","alias-as-parent":"os.path.extra"}[kind]
                view.write_text(view.read_text().replace("xml.etree.ElementTree",name))
            want=[run([cp,"-BS",entry],root) for cp in refs]
            if kind in ("namespace","changed-path"):assert want==[(0,b"ready\n",b"")]*2,(kind,want)
            else:assert all(v[0]!=0 and not v[1] and b"ModuleNotFoundError" in v[2] for v in want),(kind,want)
            got=run([cli,"--native","--experimental-origin-registry-tree","boreal","run",entry],root)
            assert got[0]!=0 and not got[1],(kind,got)
            if kind in ("namespace","pyfile"):assert "同名搜索候选".encode() in got[2] or "根外源".encode() in got[2],(kind,got)
            else:assert b"native registry" in got[2],(kind,got)
            print("NATIVE_REGISTRY_TREE_REFUSED",kind,flush=True)

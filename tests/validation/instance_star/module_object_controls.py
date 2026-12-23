"""真实模块身份不是任意模块回边、同名目录或未知覆盖的权限。"""
from pathlib import Path
import shutil
import tempfile

def controls(cli, refs, fixtures, run):
    with tempfile.TemporaryDirectory(prefix="module-object-") as td:
        for case in ("collision","stale","cycle","outside"):
            root=Path(td)/case;shutil.copytree(fixtures/"native_module_object_graph",root,ignore=shutil.ignore_patterns("__pycache__"))
            pkg=root/"saffron";init=pkg/"__init__.py"
            if case=="collision":
                other=pkg/"branch";other.mkdir();(other/"__init__.py").write_text("v=53\n")
            elif case=="stale":init.write_text(init.read_text().replace("from .reader import *","branch=None\nfrom .reader import *"))
            elif case=="outside":
                (root/"unseen.py").write_text("mark=29\n")
                init.write_text("import unseen\n"+init.read_text())
            else:
                a=pkg/"sub";a.mkdir();(a/"__init__.py").write_text("import saffron.peer as link\n")
                (a/"leaf.py").write_text("v=1\n");(pkg/"peer.py").write_text("import saffron.sub.leaf as keep\n")
                init.write_text("import saffron.sub as sub\n");(root/"entry.py").write_text("import saffron\nprint(saffron.sub.link.keep.v)\n")
            entry=root/"entry.py";py=[run([r,"-BS",entry],root) for r in refs]
            assert py[0]==py[1] and py[0][0]==0 and not py[0][2],(case,py)
            got=run([cli,"--native","--experimental-origin-module-values","saffron","run",entry],root)
            assert got[0]!=0 and not got[1],(case,got)
            why={"collision":"其他运行时搜索候选","cycle":"不可途经正在初始化的非结构祖先","outside":"源初始化器效果未证明","stale":"unproven parent attribute"}[case]
            assert why.encode() in got[2],(case,got[2].decode())
            print("MODULE_OBJECT_REFUSED",case,flush=True)

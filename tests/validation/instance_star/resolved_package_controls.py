"""独立的负图：不把同名占位、未发布键或平级执行环升级为实际包许可。"""
from pathlib import Path
import shutil
import tempfile

def controls(cli, refs, fixtures, run):
    with tempfile.TemporaryDirectory(prefix="ryu-resolved-control-") as td:
        root=Path(td)
        for case in ("collision","unpublished","cycle"):
            src=root/case
            if case=="cycle":
                base=src/"base";one=base/"a";two=base/"b";one.mkdir(parents=True);two.mkdir()
                (src/"entry.py").write_text("import base\n")
                (base/"__init__.py").write_text("from base.a import v\n")
                (one/"__init__.py").write_text("from base.b import v\n")
                (two/"__init__.py").write_text("from base.a import v\n")
                owner="base"
            else:
                shutil.copytree(fixtures/"native_resolved_fromlist_graph",src,ignore=shutil.ignore_patterns("__pycache__"))
                base=src/"oriole";owner="oriole"
                if case=="collision":
                    alternative=base/"mint";alternative.mkdir();(alternative/"__init__.py").write_text("value=101\n")
                else:
                    p=base/"__init__.py";p.write_text(p.read_text().replace("shadow as alias, mint","unknown as alias, mint"))
            entry=src/"entry.py"
            py=[run([r,"-BS",entry],src) for r in refs]
            if case=="collision":assert py[0]==py[1] and py[0][0]==0 and b"(True, 101)" in py[0][1],py
            else:assert all(p[0]!=0 and b"ImportError" in p[2] for p in py),py
            got=run([cli,"--native","--experimental-origin-package-fromlist",owner,"run",entry],src)
            assert got[0]!=0 and not got[1],(case,got)
            expected={"cycle":"普通包导入环","unpublished":"无先行发布","collision":"其他运行时搜索候选"}[case]
            assert expected.encode() in got[2],(case,got)
            print("RESOLVED_PACKAGE_REJECT",case,flush=True)

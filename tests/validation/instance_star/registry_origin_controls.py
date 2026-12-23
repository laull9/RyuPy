"""同名本地文件、命名空间竞争、已注册模块缺键、无真实注册不能因静态表猜测而成功。"""
from pathlib import Path
import shutil
import tempfile

def controls(cli, refs, fixtures, run):
    flag="--experimental-origin-native-names"
    with tempfile.TemporaryDirectory(prefix="ryupy-registry-controls-") as tmp:
        root=Path(tmp);shadow=root/"shadow"
        shutil.copytree(fixtures/"native_star_interface_shadow",shadow,ignore=shutil.ignore_patterns("__pycache__"))
        sample=shadow/"entry.py"
        a,b=[run([c,"-BS",sample],root) for c in refs]
        assert a==b and a[0]==0 and not a[2] and a[1],(a,b)
        assert run([cli,"--native","run",sample],root)==a
        rc,out,err=run([cli,"--native",flag,"signalbox","run",sample],root)
        assert rc!=0 and not out and "根外源".encode() in err,(rc,out,err)
        for module,key,kind in (("operator","itemgetter","missing-key"),("numbers","Number","absent"),
                                ("operator","add","namespace"),("operator","add","extension")):
            project=root/kind;shutil.copytree(fixtures/"native_star_interface_cold",project,ignore=shutil.ignore_patterns("__pycache__"))
            (project/"works"/"__init__.py").write_text(f"from {module} import {key} as merge\nfrom .level import *\n")
            entry=project/"entry.py";entry.write_text("import works\nprint('ready')\n")
            if kind=="namespace":(project/module).mkdir()
            # 不执行伪造的二进制；该拼写也不是 CPython 的真实后缀，故 CP 仍正常选库。
            if kind=="extension":(project/(module+".unrecognized.so")).touch()
            results=[run([c,"-BS",entry],root) for c in refs]
            assert results[0]==results[1]==(0,b"ready\n",b""),results
            got=run([cli,"--native",flag,"works","run",entry],root)
            assert got[0]!=0 and not got[1],got
            reason=b"exact live dictionary origin" if kind in ("missing-key","absent") else "同名搜索候选".encode()
            assert reason in got[2],(kind,got)
            print("REFUSED",kind,flush=True)

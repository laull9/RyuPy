"""显式包星号：成员/命名 fromlist 与换代重试在两个 CP、JIT、删源搬迁 OneFile 上逐字比较。"""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile

FIXTURES = Path(__file__).resolve().parents[2]/"fixtures"

def run(argv,cwd,env=None):
    p=subprocess.run([str(x) for x in argv],cwd=cwd,env=env,timeout=600,capture_output=True)
    return p.returncode,p.stdout,p.stderr

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("cli","cp39","cp312"):ap.add_argument(name,type=Path)
    ap.add_argument("--onefile",action="store_true")
    args=ap.parse_args()
    cli=args.cli.resolve(); refs=[p.resolve() for p in (args.cp39,args.cp312)]
    for name,endpoint in (("native_star_membership","uno.exports"),("native_star_package_retry","neb.table")):
        with tempfile.TemporaryDirectory(prefix="ryupy-package-star-") as tmp:
            root=Path(tmp); source=root/"src"
            shutil.copytree(FIXTURES/name,source,ignore=shutil.ignore_patterns("__pycache__"))
            entry=source/"entry.py"
            a,b=[run([cp,"-BS",entry],root) for cp in refs]
            assert a==b and a[0]==0 and a[1] and not a[2],(a,b)
            default=run([cli,"--native","run",entry],root)
            assert default[0]!=0 and not default[1] and b"E0100" in default[2],default
            pref=[cli,"--native","--experimental-package-star",endpoint]
            check=run([*pref,"run",entry],root)
            assert check==a,(check,a)
            print(name,"JIT",hashlib.sha256(a[1]).hexdigest(),flush=True)
            if not args.onefile:continue
            out=root/"build"
            compiled=run([*pref,"build",entry,"--onefile","-o",out],root)
            assert compiled[0]==0,compiled
            assert list(out.rglob("*.ilc.rsp"))
            assert not any(p.is_file() and (p.suffix in {".py",".pyc"} or "libpython" in p.name.lower()) for p in (out/"entry.dist").rglob("*"))
            target=root/"迁移";target.mkdir()
            app=target/"app";shutil.move(out/"entry.onefile/entry",app)
            shutil.rmtree(source);shutil.rmtree(out)
            clean=root/"empty";clean.mkdir()
            env=dict(PATH="",HOME=str(clean),TMPDIR=str(clean),LC_ALL="C.UTF-8",DOTNET_ROOT="/missing",PYTHONHOME="/missing",PYTHONPATH="/missing",
                     LD_DEBUG="files",LD_DEBUG_OUTPUT=str(root/"loader"))
            result=run([app],clean,env)
            assert result==a,(result,a)
            logs=[f.read_bytes().lower() for f in root.glob("loader.*")]
            assert sum(b"transferring control:" in v for v in logs)>=2
            assert not any(k in v for v in logs for k in (b"libcoreclr",b"libpython",b"libhostfxr",b"ryupy.cpython"))
            assert not list(clean.iterdir())
            print(name,"OneFile",hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)

if __name__=="__main__":main()

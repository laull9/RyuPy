"""一次编译，多次真实运行：每个导出序列由两个固定 CPython 即时产生预期。"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

CASES = ("string","broken-string","empty-string","bytes","empty-bytes","bytearray","empty-bytearray",
         "range","empty-range","mapping","none","int","float","bool","set","frozenset","indexed")

def run(argv,cwd,kind,env=None):
    p=subprocess.run([str(x) for x in argv],input=(kind+"\n").encode(),cwd=cwd,env=env,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45)
    return p.returncode,p.stdout,p.stderr

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli",type=Path)
    parser.add_argument("cp39",type=Path)
    parser.add_argument("cp312",type=Path)
    parser.add_argument("--onefile",action="store_true")
    args=parser.parse_args()
    cli=args.cli.resolve()
    cpython=[p.resolve() for p in (args.cp39,args.cp312)]
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="ryupy-indexed-star-") as tmp:
        root=Path(tmp)
        src=root/"src"
        shutil.copytree(here/"sequence_cli",src,ignore=shutil.ignore_patterns("__pycache__"))
        entry=src/"main.py"
        oracle={}
        for kind in CASES:
            a,b=[run([cp,"-BS",entry],root,kind) for cp in cpython]
            assert a==b and a[0]==0 and not a[2],(kind,a,b)
            oracle[kind]=a
        prefix=[cli,"--native","--experimental-ordinary-star","--instance-module","owner","--instance-module","source","build",entry]
        jit=root/"jit"
        subprocess.run([*prefix,"-o",jit],cwd=root,check=True,timeout=120)
        for kind in CASES:
            out=run([jit/"main"],root,kind)
            assert out==oracle[kind],(kind,out,oracle[kind])
        print("JIT",len(CASES),hashlib.sha256(b"".join(oracle[k][1] for k in CASES)).hexdigest(),flush=True)
        if not args.onefile:return
        out=root/"build"
        subprocess.run([*prefix,"--onefile","--resources",src/"resources.json","-o",out],cwd=root,check=True,timeout=900)
        assert list(out.rglob("*.ilc.rsp"))
        assert not any(p.is_file() and (p.suffix in {".py",".pyc"} or "libpython" in p.name.lower()) for p in (out/"main.dist").rglob("*"))
        target=root/"仅应用"; target.mkdir()
        app=target/"app"; shutil.move(out/"main.onefile/main",app)
        for old in (jit,out,src):shutil.rmtree(old)
        clean=root/"empty";clean.mkdir()
        env={"PATH":"","HOME":str(clean),"TMPDIR":str(clean),"LC_ALL":"C.UTF-8","PYTHONHOME":"/absent","PYTHONPATH":"/absent","DOTNET_ROOT":"/absent"}
        for kind in CASES:
            value=run([app],clean,kind,env)
            assert value==oracle[kind],(kind,value,oracle[kind])
        env.update(LD_DEBUG="files",LD_DEBUG_OUTPUT=str(root/"loader"))
        assert run([app],clean,"indexed",env)==oracle["indexed"]
        logs=[p.read_bytes().lower() for p in root.glob("loader.*")]
        assert sum(b"transferring control:" in data for data in logs)>=2
        assert not any(k in data for data in logs for k in (b"libpython",b"ryupy.cpython",b"libcoreclr",b"libhostfxr"))
        assert not list(clean.iterdir())
        print("ONEFILE",len(CASES),hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)

if __name__=="__main__":
    main()

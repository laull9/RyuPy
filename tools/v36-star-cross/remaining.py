"""Remaining v36 actual isolation only; no replay of completed receiver/deletion inputs."""
from pathlib import Path
import os,re,runpy,subprocess,sys,tempfile,hashlib

ROOT=Path(__file__).resolve().parents[2]
cli,cp39,cp312=[str(Path(p).resolve()) for p in sys.argv[1:]]
receiver=ROOT/"tests/validation/hybrid_native_owner_demand/check.py"
sys.path.insert(0,str(receiver.parent))
try:
    checker=runpy.run_path(str(receiver))
    chosen={"a_no_globals_explicit":checker["CASES"]["a_no_globals_explicit"]}
finally:
    sys.path.pop(0)

# Independent, unmodified source units; only the entry imports existing independent hard graph.
files=dict(chosen["a_no_globals_explicit"]["files"])
fixture=ROOT/"tests/cases/ordinary_mi_setter_dictionary/setter_hard_dag"
files["shapes.py"]=(fixture/"shapes.py").read_text()
files["entry.py"]+="\n"+(fixture/"entry.py").read_text()
with tempfile.TemporaryDirectory(prefix="v36-receiver-setter-isolation-") as tmp:
    w=Path(tmp);src=w/"source";src.mkdir()
    for name,body in files.items():
        (src/name).write_bytes(body.encode())
        print("V36_ISOLATION_SOURCE",name,hashlib.sha256((src/name).read_bytes()).hexdigest(),flush=True)
    entry=src/"entry.py"
    def run(args):
        return subprocess.run([str(a) for a in args],cwd=w,capture_output=True,timeout=600)
    refs=[run([cp,"-BS",entry]) for cp in (cp39,cp312)]
    assert all(p.returncode==0 and not p.stderr for p in refs) and refs[0].stdout==refs[1].stdout,refs
    print("V36_ISOLATION_CP",[p.stdout for p in refs],flush=True)
    flags=["--native","--experimental-native-star-receiver"]
    jit=run([cli,*flags,"run",entry])
    print("V36_ISOLATION_JIT",jit.returncode,jit.stdout,jit.stderr,flush=True)
    out=w/"out"
    build=run([cli,*flags,"build",entry,"--onefile","-o",out])
    print("V36_ISOLATION_BUILD",build.returncode,build.stdout,build.stderr,flush=True)
    assert build.returncode==1 and not build.stdout and b"E0100" in build.stderr,build
    assert not list(out.rglob("*.ilc.rsp")) and not list(out.rglob("entry.dll")) and not list(out.rglob("entry.onefile/entry"))
    assert all((src/n).read_bytes()==v.encode() for n,v in files.items())
    print("V36_ISOLATION_NO_PE_ILC_LAUNCHER",flush=True)

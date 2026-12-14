#!/usr/bin/env python3
"""Stdlib-only differential verifier. Run: python3 check.py /path/to/3.12.13 /path/to/3.13.3"""
import subprocess,sys,hashlib
cases={}
cases["minimal"] = """from contextlib import asynccontextmanager

events = []
@asynccontextmanager
async def manager():
    events.append("started")
    try:
        yield 5
    finally:
        events.append("finished")

async def use():
    context = manager()
    events.append("created")
    async with context as value:
        events.append(value)

try:
    use().send(None)
except StopIteration:
    print(events)
"""
cases["direct"] = """events=[]
async def unit(mode):
    try:
        if mode == "empty":
            return
        try:
            yield "entered"
        except ValueError:
            if mode == "swallow":
                return
            raise
        if mode == "many":
            yield 123
    finally:
        events.append("finally")

class Raw:
    def __init__(self,mode):
        self.gen=unit(mode)
    def __aenter__(self):
        return self.gen.__anext__()
    def __aexit__(self,t,value,tb):
        if t is None:
            return self.gen.__anext__()
        return self.gen.athrow(value)

async def trial(label):
    m=Raw(label)
    try:
        async with m as value:
            events.append(value)
            if label == "swallow":
                raise ValueError("sentinel")
    except BaseException as e:
        events.append(type(e).__name__)
    else:
        events.append("accepted")
    await m.gen.aclose()

for label in ["ok","empty","many","swallow"]:
    events.clear()
    try:
        trial(label).send(None)
    except StopIteration:
        print(label,events)
"""
cases["semantics"] = """from contextlib import asynccontextmanager

events = []

class Pause:
    def __init__(self, label):
        self.label = label
    def __await__(self):
        return (yield self.label)

async def source(mode):
    events.append("start")
    try:
        await Pause("enter")
        if mode == "empty":
            return
        try:
            yield None
        except BaseException as error:
            events.append("injected")
            if mode == "swallow":
                return
            if mode == "replace":
                raise ValueError("replacement")
            if mode == "again":
                yield 2
            raise
        if mode == "many" or mode == "badclose":
            yield 3
        if mode == "leak-stop":
            raise StopIteration("leaked")
        if mode == "leak-async":
            raise StopAsyncIteration("leaked")
    finally:
        await Pause("cleanup")
        events.append("clean")
        if mode == "badclose":
            raise ValueError("bad-cleanup")

managed = asynccontextmanager(source)

def drive(awaitable, throw_at_body=None):
    move = None
    pending = None
    while True:
        try:
            if pending is not None:
                ex = pending
                pending = None
                move = awaitable.throw(ex)
            else:
                move = awaitable.send(None)
        except StopIteration as done:
            return done.value
        events.append(move)
        if move == "body":
            pending = throw_at_body

async def run(mode, mark):
    manager = managed(mode)
    events.append("factory")
    try:
        async with manager as item:
            events.append("none" if item is None else "other")
            if mode == "reenter":
                try:
                    async with manager:
                        events.append("wrong")
                except AttributeError:
                    events.append("reenter-denied")
            if mode == "return":
                return "returned"
            await Pause("body")
            if mark is not None and mode != "inject":
                raise mark
    except BaseException as caught:
        return (type(caught).__name__, str(caught), caught is mark,
                type(caught.__cause__).__name__, type(caught.__context__).__name__,
                mark is not None and caught.__context__ is mark)
    return "ok"

for label, error in [
    ("ok", None), ("return", None), ("empty", None), ("many", None),
    ("badclose", None), ("reenter", None), ("propagate", ValueError("same")),
    ("propagate", RuntimeError("same")), ("propagate", StopIteration("same")),
    ("propagate", StopAsyncIteration("same")),
    ("inject", BaseException("external")), ("swallow", ValueError("same")),
    ("again", ValueError("same")), ("replace", ValueError("same")),
    ("leak-stop", None), ("leak-async", None)
]:
    events.clear()
    output = drive(run(label, error),error if label == "inject" else None)
    print(label, output, events)
events.clear()
cm = managed("ok")
print("first", drive(cm.__aenter__()))
print("exit", drive(cm.__aexit__(None,None,None)))
print("closed-exit", drive(cm.__aexit__(None,None,None)))
try:
    drive(cm.__aenter__())
except AttributeError:
    print("terminal-reentry", events)
"""
cases["cause"] = """from contextlib import asynccontextmanager

@asynccontextmanager
async def probe(mode):
    try:
        yield 1
    except BaseException as error:
        if mode == "cause-same":
            raise RuntimeError("synthetic wrapper") from error
        if mode == "cause-fresh":
            raise RuntimeError("synthetic wrapper") from StopAsyncIteration("same-text")
        if mode == "cause-ordinary":
            raise RuntimeError("synthetic wrapper") from error
        if mode == "replace-same":
            raise ValueError("same-text")
        raise

async def compare(mode,original):
    try:
        async with probe(mode):
            raise original
    except BaseException as got:
        print(mode,type(got).__name__,got is original,got.__cause__ is original,
              type(got.__cause__).__name__,got.__context__ is original)

for label, marker in [("cause-same",StopAsyncIteration("same-text")),
                      ("cause-same",StopIteration("same-text")),
                      ("cause-fresh",StopAsyncIteration("same-text")),
                      ("cause-ordinary",ValueError("same-text")),
                      ("replace-same",ValueError("same-text"))]:
    try:
        compare(label,marker).send(None)
    except StopIteration:
        pass
"""
cases["reentry"] = """from contextlib import asynccontextmanager

class Pause:
    def __await__(self):
        return (yield "hold")
@asynccontextmanager
async def managed():
    await Pause()
    try:
        yield "ready"
    finally:
        await Pause()

def step(it):
    try:
        print("suspended",it.send(None))
    except StopIteration as result:
        print("completed",result.value)
    except (AttributeError,RuntimeError) as error:
        print(type(error).__name__,str(error))

m = managed()
a = m.__aenter__()
b = m.__aenter__()
step(a)
step(b)
step(a)
step(a)
c = m.__aexit__(None,None,None)
step(c)
step(m.__aexit__(None,None,None))
step(c)
step(c)
"""
cases["cancel"] = """import asyncio
from contextlib import asynccontextmanager

events=[]
@asynccontextmanager
async def scope():
    events.append("open")
    try:
        yield 7
    except asyncio.CancelledError as e:
        events.append(e)
        raise
    finally:
        await asyncio.sleep(0)
        events.append("final")

async def task():
    try:
        async with scope() as v:
            assert v == 7
            asyncio.current_task().cancel("interrupt")
            await asyncio.sleep(0)
    except asyncio.CancelledError as e:
        assert e is events[1]
        assert events[0] == "open" and events[2:] == ["final"]
        print("cancel", str(e), e is events[1], events[2])
asyncio.run(task())
"""
expected={
"minimal":"6453f990d77e441254e1ebe9c6fd2b2ae1a1da521016318d838ff0ce8cb2a034",
"direct":"330d40beb69b0ca484995b0b30601636a935d0b13981b967e2b960d692f7b59c",
"semantics":"c3c97dcc30ce619e7bf988f0c01ad8f6238d56f4dce0e672b10e6122bb6bd756",
"cause":"d9b58cca4a6b75e22b3e4501952f587592f6517f98dbcbb4caecab4e563227e8",
"reentry":"4eda782b22d159d040af3d356e654495af5016a87a766ddb389cbf1abd1b13ce",
"cancel":"ea1f4dcc584683557eeaf032bedab23f397ac1e173f7cfc513cc4f37ad0396b6"}
def check(py,version):
    assert subprocess.check_output([py,"-IBS","-c","import sys;print(sys.implementation.name,sys.version.split()[0])"])==("cpython "+version+"\n").encode()
    for name,source in cases.items():
        r=subprocess.run([py,"-IBS","-c",source],capture_output=True,timeout=20)
        if r.returncode or r.stderr or hashlib.sha256(r.stdout).hexdigest()!=expected[name]:
            raise RuntimeError((name,r.returncode,r.stdout,r.stderr))
        print(version,name,len(r.stdout),hashlib.sha256(source.encode()).hexdigest(),expected[name])

# Linux diagnostic only: a matching output does not prove matching ILC provenance.
def smoke(cli, case, mode, dest):
    import os, pathlib, shutil, tempfile, re
    Path=pathlib.Path
    options={"jit":[], "directory":["--aot"], "onefile":["--onefile"]}[mode]
    cli=Path(cli).resolve(strict=True)
    root=Path(dest).resolve()
    root.mkdir(parents=True,exist_ok=False)
    def require(cond,where):
        if not cond: raise RuntimeError((case,mode,where))
    require("RYUPY_RUNTIME_DIR" not in os.environ,"runtime override")
    require(bool(shutil.which("strace")),"needs strace")
    dotnet=Path(shutil.which("dotnet")).resolve(strict=True)
    with tempfile.TemporaryDirectory() as td:
        src=Path(td)/(case+".py")
        src.write_bytes(cases[case].encode())
        build=root/"build"
        build.mkdir()
        args=[str(cli),"--native","build",str(src),"-o",str(build),*options]
        print("build",args,flush=True)
        r=subprocess.run(args,cwd=td,capture_output=True,timeout=1800)
        (root/"build.stdout").write_bytes(r.stdout)
        (root/"build.stderr").write_bytes(r.stderr)
        require(r.returncode==0,"compile or publish failed; inspect build.stderr")
        original=build if mode=="jit" else build/(case+(".dist" if mode=="directory" else ".onefile"))
        require(original.is_dir() and not original.is_symlink(),"publish root")
        moved=root/"移动 run"
        files=[p for p in original.rglob("*") if p.is_file()]
        require(not any(p.is_symlink() for p in original.rglob("*")),"symlink in publish")
        require(not any("libpython" in p.name.lower() or p.suffix.lower() in (".py",".pyc",".pyo",".pyz") for p in files),"source or libpython payload")
        require(mode!="onefile" or len(files)==1,"not a single file")
        shutil.move(original,moved)
        app=moved/(case+".dll" if mode=="jit" else case)
        require(app.is_file(),"entry layout")
        require(app.read_bytes()[:4].startswith(b"MZ" if mode=="jit" else b"\x7fELF"),"binary format")
        for file in moved.rglob("*"):
            if file.is_file(): print(hashlib.sha256(file.read_bytes()).hexdigest(),file.relative_to(moved))
        launch=([str(dotnet)] if mode=="jit" else [])+[str(app)]
    require(not src.exists(),"source still present")
    env=dict(PATH="/missing",HOME=str(root),LANG="C.UTF-8",PYTHONHOME="/missing",PYTHONPATH="/missing",
             DOTNET_ROOT=str(dotnet.parent) if mode=="jit" else "/missing",TMPDIR=str(root))
    trace=root/"file.trace"
    r=subprocess.run([shutil.which("strace"),"-f","-s","4096","-e","trace=%file,execve,execveat","-o",str(trace),"--",*launch],
                     capture_output=True,timeout=45,cwd=root,env=env)
    (root/"stdout").write_bytes(r.stdout)
    (root/"stderr").write_bytes(r.stderr)
    require(r.returncode==0,"runtime error; inspect stderr")
    log=trace.read_bytes().lower()
    require(b"libpython" not in log and not re.search(rb'\.py[co]?"',log),"runtime python lookup")
    require(log.count(b"execve(")==1 and b"execveat(" not in log,"unexpected child execution")
    require(not r.stderr and hashlib.sha256(r.stdout).hexdigest()==expected[case],"output mismatch")
    print("observable match only",case,mode,len(r.stdout),expected[case])

if __name__=="__main__":
    if not __debug__: raise RuntimeError("assertions required")
    _,cp12,cp13,*args=sys.argv
    check(cp12,"3.12.13")
    check(cp13,"3.13.3")
    if args: smoke(*args)

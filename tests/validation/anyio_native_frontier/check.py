"""Compare unmodified AnyIO source and a separate same-CP pyc-only publication. No module replacements."""
import os, sys, tempfile, hashlib, json, importlib.metadata as md, py_compile, base64
from pathlib import Path
from contextlib import nullcontext
assert __debug__ and sys.version.split()[0] in ("3.12.13","3.13.3")
P=Path(os.environ["P"]).resolve()
sys.path.append(str(P))
distribution=md.distribution("anyio")
assert distribution.version=="4.16.0"
assert md.version("idna")=="3.20" and md.version("typing_extensions")=="4.16.0"
all_files={}
for p in distribution.files:
    if str(p).startswith("anyio/") and str(p).endswith(".py"):
        data=p.locate().read_bytes()
        assert p.hash.mode=="sha256" and base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")==p.hash.value
        all_files[str(p)]=hashlib.sha256(data).hexdigest()
assert all_files["anyio/_core/_concurrency_utils.py"]=="92f45732b9c3aa041306465cf9fdbbf7e9419d933861b493a17aa19c05027d27"
assert all_files["anyio/_lazyimport.py"]=="3bda498fc4ab3abd3bbe6e1b01ea22603388e9a65997cb90db9e2165f1c95189"
print("python",sys.version.split()[0],"files",len(all_files),hashlib.sha256(json.dumps(all_files,sort_keys=True).encode()).hexdigest())
code=compile(Path(sys.argv[1]).read_bytes(),"narrow.py","exec")
pure="--pyc" in sys.argv
observe="--trace" in sys.argv
with (tempfile.TemporaryDirectory() if pure else nullcontext(str(P))) as folder:
    root=Path(folder)
    if pure:
        for name in all_files:
            dest=root/(name+"c")
            dest.parent.mkdir(parents=True,exist_ok=True)
            py_compile.compile(str(P/name),cfile=str(dest),dfile=str(root/name),doraise=True)
        assert not list(root.rglob("*.py"))
        sys.path.insert(0,str(root))
    hits={}
    paths={}
    def trace(frame,event,arg):
        mod=frame.f_globals.get("__name__","")
        if event=="call":
            if not mod.startswith("anyio"):
                return None
            hits.setdefault(mod,set()).add(frame.f_code.co_qualname)
        if event=="line" and mod in {"anyio","anyio._lazyimport","anyio._core._concurrency_utils"}:
            paths.setdefault(mod,set()).add(frame.f_lineno)
        return trace
    if observe:sys.settrace(trace)
    exec(code,{"__name__":"__main__"})
    if observe:sys.settrace(None)
    pkg=sys.modules["anyio"]
    names=sorted(n for n in sys.modules if n=="anyio" or n.startswith("anyio."))
    for n in names:
        p=Path(sys.modules[n].__file__).resolve()
        assert p.is_relative_to(root/"anyio") and p.suffix==(".pyc" if pure else ".py"),p
    assert pkg.as_completed is sys.modules["anyio._core._concurrency_utils"].as_completed
    assert pkg.as_completed.__wrapped__.__code__.co_firstlineno==96
    print("mode","pyc" if pure else "source","modules",len(names),"fileio","anyio._core._fileio" in names,"owner",pkg.as_completed.__module__)
    print("names",",".join(names))
    if observe:
        for name in sorted(paths):
            print(name,sorted(paths[name]))
        assert {"as_completed","as_completed.<locals>.runner"} <= hits["anyio._core._concurrency_utils"]
        assert {"TaskGroup._spawn","TaskGroup._spawn.<locals>.task_done","CancelScope._deliver_cancellation","TaskGroup.__aexit__"} <= hits["anyio._backends._asyncio"]
        assert {"TaskHandle.status","TaskHandle.return_value","TaskHandle._run_coro"} <= hits["anyio._core._tasks"]
        assert {"MemoryObjectSendStream.clone","MemoryObjectSendStream.send_nowait","MemoryObjectReceiveStream.receive"} <= hits["anyio.streams.memory"]
        print("real scheduler task and stream code observed")

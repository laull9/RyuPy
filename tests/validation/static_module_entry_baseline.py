"""Observe original module CLI; no module execution shim or product changes."""
import os, pathlib, subprocess, sys, shutil, hashlib
P=pathlib.Path
product, work, cli, cp39, cp312 = map(P, sys.argv[1:])
work.mkdir()
root=work/"fixture"; root.mkdir()
args=["two words","--literal",""]
def write(path,text):
    p=root/path; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(text,encoding="utf8")
    print("SOURCE",path,hashlib.sha256(p.read_bytes()).hexdigest(),flush=True)
common = """import sys
print("META", __name__, repr(__package__), __spec__.name, repr(__spec__.parent))
print("ARGV", repr(sys.argv[1:]))
print("PATH", sys.argv[0], __file__, sys.path[0], __spec__.origin, sep="|")
"""
write("entrymod.py",common+"""if __name__ == "__main__":
    import __main__, entrymod
    print("IDENT", __main__ is sys.modules["__main__"], entrymod is __main__, entrymod.__name__)
""")
write("pack/__init__.py",'print("PARENT")\n')
write("pack/sibling.py",'value = 17\n')
write("pack/sub.py",common+"""from .sibling import value
print("REL", value)
if __name__ == "__main__":
    import __main__, pack, pack.sub
    print("IDENT", __main__ is sys.modules["__main__"], pack.sub is __main__, pack.sub.__name__)
""")
write("pack/__main__.py",common+"""from .sibling import value
print("REL", value)
if __name__ == "__main__":
    import __main__, pack, pack.__main__
    print("IDENT", __main__ is sys.modules["__main__"], pack.__main__ is __main__, pack.__main__.__name__)
""")
write("empty/__init__.py",'print("EMPTY_PARENT")\n')
write("amb.py",'print("AMB_FILE")\n')
write("amb/__init__.py",'print("AMB_PACKAGE")\n')
write("amb/__main__.py",common+'print("AMB_MAIN")\n')
write("script.py",'''import sys
print("SCRIPT", __name__)
print("SCRIPTPACK", repr(__package__))
print("SCRIPTSPEC", repr(__spec__))
print("ARGV", repr(sys.argv[1:]))
print("PATH", sys.argv[0], __file__, sys.path[0], sep="|")
''')
env={k:v for k,v in os.environ.items() if k not in ("PYTHONPATH","PYTHONHOME","RYUPY_RUNTIME_DIR")}
env["PYTHONDONTWRITEBYTECODE"]="1"
def run(label,cmd,cwd=root,timeout=900):
    p=subprocess.run([str(x) for x in cmd],cwd=cwd,env=env,capture_output=True,timeout=timeout)
    print("OBS",label,"exit",p.returncode,"stdout",len(p.stdout),"stderr",len(p.stderr),flush=True)
    print("stdout",repr(p.stdout.decode("utf8",errors="replace")),flush=True)
    print("stderr",repr(p.stderr.decode("utf8",errors="replace")),flush=True)
    return p
def semantic(p):
    return [l for l in p.stdout.decode().splitlines() if not l.startswith("PATH|")]
def paths(p,target):
    for l in p.stdout.decode().splitlines():
        if l.startswith("PATH|"):
            parts=l.split("|")
            assert len(parts)==5 and all(P(v)==root/target for v in (parts[1],parts[2],parts[4])) and P(parts[3])==root,parts
def cp_expect(label,p,target,canonical,package,parent=False,rel=False,amb=False):
    assert p.returncode==0 and not p.stderr,(label,p.returncode)
    lines=semantic(p)
    want=(["PARENT"] if parent else ["AMB_PACKAGE"] if amb else [])+[f"META __main__ {package!r} {canonical} {package!r}",f"ARGV {args!r}"]
    if rel: want+=["REL 17"]
    if amb: want+=["AMB_MAIN"]
    else:
        want += [f"META {canonical} {package!r} {canonical} {package!r}", f"ARGV {args!r}"]
        if rel: want+=["REL 17"]
        want += [f"IDENT True False {canonical}"]
    assert lines==want,(label,lines,want)
    paths(p,target)
for cp in (cp39,cp312):
    v=run("version",[cp,"-V"]); assert v.returncode==0
    for target,source,canon,pack,parent,rel,amb in [
        ("entrymod","entrymod.py","entrymod","",False,False,False),
        ("pack.sub","pack/sub.py","pack.sub","pack",True,True,False),
        ("pack","pack/__main__.py","pack.__main__","pack",True,True,False),
        ("amb","amb/__main__.py","amb.__main__","amb",False,False,True)]:
        label=f"{cp.parent.parent.name}:{target}"
        cp_expect(label,run(label,[cp,"-B","-m",target,*args]),source,canon,pack,parent,rel,amb)
    for target in ("empty","missing_module"):
        p=run(f"{cp.parent.parent.name}:{target}",[cp,"-B","-m",target,*args])
        assert p.returncode!=0 and b"No module named" in p.stderr,(target,p.stderr)
    p=run(f"{cp.parent.parent.name}:script",[cp,"-B",root/"script.py",*args])
    assert p.returncode==0 and semantic(p)==["SCRIPT __main__","SCRIPTPACK None","SCRIPTSPEC None",f"ARGV {args!r}"]
for target in ("entrymod","pack.sub","pack","amb","empty","missing_module"):
    p=run(f"ryupy-run-module:{target}",[cli,"--native","run","-m",target,"--",*args])
    assert p.returncode!=0 and not p.stdout and b"unexpected argument" in p.stderr and b"-m" in p.stderr,(target,p.stderr)
out=work/"module-out"
p=run("ryupy-native-module-AOT-rejected",[cli,"--native","-m","entrymod","--mode","standalone","-o",out])
assert p.returncode!=0 and not p.stdout and b"unexpected argument" in p.stderr and b"-m" in p.stderr
assert not out.exists()
p=run("ryupy-script-JIT",[cli,"--native","run",root/"script.py","--",*args])
assert p.returncode==0 and "SCRIPT __main__" in semantic(p) and f"ARGV {args!r}" in semantic(p)
script_jit=semantic(p)
out=work/"script-aot"
p=run("ryupy-script-AOT-build",[cli,"--native","build",root/"script.py","--aot","-o",out])
assert p.returncode==0
dist=out/"script.dist"; exe=dist/"script"
assert exe.is_file() and exe.read_bytes()[:4]==b"\x7fELF"
print("AOT_CONTROL",exe,"ELF",hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
moved=work/"moved"; shutil.move(dist,moved)
(root/"script.py").unlink()
assert not any(p.suffix in (".py",".pyc") for p in moved.rglob("*") if p.is_file())
p=run("ryupy-script-AOT-moved-source-deleted",[moved/"script",*args],cwd=work)
assert p.returncode==0 and semantic(p)==script_jit
print("BASELINE: dual CP module semantics passed; seven native -m syntax rejections; script JIT and moved source-deleted AOT controls passed. No module AOT produced.",flush=True)

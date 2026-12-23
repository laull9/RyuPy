"""CPython版本化模块 __annotations__ attribute 懒建与裸名区别。"""
import pathlib,subprocess,sys,tempfile
P=pathlib.Path
cases={
 "deleted_internal":{
   "probe.py":"""declared:int
def clear():
    global __annotations__
    del __annotations__
def bare():
    try: return __annotations__
    except NameError: return "unbound"
""",
   "entry.py":"""import probe
print("initial",probe.__annotations__)
probe.clear()
print("bare",probe.bare())
try:
    value=probe.__annotations__
    print("attribute",value,probe.bare() is value)
except AttributeError:
    print("attribute missing",probe.bare())
"""
 },
 "empty":{
  "probe.py":"pass\n",
  "entry.py":"""import probe
try:
    print("attribute",probe.__annotations__, "__annotations__" in probe.__dict__)
except AttributeError:
    print("attribute missing","__annotations__" in probe.__dict__)
"""
 },
 "replaced":{
  "probe.py":"declared:int\n__annotations__=None\n",
  "entry.py":"""import probe
print("attribute is None",probe.__annotations__ is None)
del probe.__annotations__
print("after delete key", "__annotations__" in probe.__dict__)
try:
    print("attribute",probe.__annotations__)
except AttributeError:
    print("attribute missing")
"""
 }
}
for name,files in cases.items():
 with tempfile.TemporaryDirectory(prefix="annotation-lazy-") as td:
    d=P(td)
    for f,v in files.items():(d/f).write_text(v)
    for cp in map(P,sys.argv[1:]):
        version=subprocess.check_output([cp,"-V"]).strip()
        result=subprocess.run([str(cp),"-BS",str(d/"entry.py")],cwd=d,capture_output=True)
        assert result.returncode==0 and not result.stderr,(name,version,result.stderr)
        print("LAZY",name,version,result.stdout,flush=True)

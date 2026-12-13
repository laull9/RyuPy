import io,sys,abc,_io,gzip,tempfile
from pathlib import Path
wrapper=io.TextIOWrapper
text=wrapper.__base__
root=text.__base__
bufferBase=io.BytesIO.__base__
classes=[wrapper,text,root,io.StringIO,io.BytesIO,bufferBase,io.IOBase,io.TextIOBase,io.BufferedIOBase]
def status(fn):
    try: fn()
    except Exception as e:return type(e).__name__
    return "ok"
assert _io.TextIOWrapper is wrapper and _io._TextIOBase is text and _io._IOBase is root
assert type(io.IOBase) is abc.ABCMeta
print("_io","ok","abc.ABCMeta","ok")
for cls in classes:
    name=cls.__name__
    method=cls.mro
    print(name,"meta",type(cls).__name__,status(lambda:cls.__class__))
    for field in ("__mro__","__bases__","__base__","__class__","custom_xyz"):
        value=getattr(cls,field,1)
        print(name,field,status(lambda:setattr(cls,field,value)),status(lambda:delattr(cls,field)))
    def update(target):
        target[0]=1
    print(name,"item",status(lambda:update(cls.__mro__)),status(lambda:update(cls.__bases__)))
    print(name,"mro",status(lambda:method(cls)),status(lambda:method(42)),status(lambda:method(x=1)),
          status(lambda:method.__self__),method is cls.mro,status(lambda:setattr(method,"custom_xyz",1)),
          status(lambda:cls.mro.custom_xyz))
    assert cls.__mro__[0] is cls and cls.__base__ is cls.__bases__[0]
def probe(name,s):
    with s:
        t=type(s)
        assert t is getattr(io,t.__name__) is getattr(_io,t.__name__)
        print(name,t.__name__,status(lambda:getattr(io,t.__name__)),t is wrapper,isinstance(s,io.IOBase),isinstance(s,io.BufferedIOBase))
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/"file"
    with gzip.open(p,"wt",encoding="utf-8") as gz:
        gz.write("尾")
    reader=gzip.open(p,"rt",encoding="utf-8")
    print("gzip-read",reader.read())
    probe("gzip",reader)
    probe("file",open(p,"rb",0))
    probe("reader",open(p,"rb"))
    probe("writer",open(p,"wb"))
    probe("random",open(p,"rb+"))
    probe("text",open(p,"rt"))

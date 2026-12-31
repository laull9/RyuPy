"""Independent public JSONDecoder/raw_decode diagnostic, no native decoder emulation."""
import json
import math
import sys

events=[]
sentinel=ValueError("json callback sentinel")

def show(tag,value):
    print("ok",tag,type(value).__name__,repr(value))

def fail(tag,exc):
    print("error",tag,type(exc).__name__,str(exc),"same",exc is sentinel)
    if isinstance(exc,json.JSONDecodeError):
        print("detail",tag,repr(exc.msg),repr(exc.doc),exc.pos,exc.lineno,exc.colno)

def observe(tag,f,log=False):
    events.clear()
    try:
        show(tag,f())
    except Exception as exc:
        fail(tag,exc)
    if log:
        print("events",tag,repr(events))

def raw():
    for tag,s,idx in (
        ("object-tail","{} tail",0),
        ("array-tail","[1,2]{}",0),
        ("next-object","[1,2]{}",5),
        ("zero-prefix","012",0),
        ("incomplete-exp","1e+",0),
        ("true-tail","trueXYZ",0),
        ("null-tail","null\n",0),
        ("float-tail","-1.25e2 !!!",0),
        ("nan-tail","NaN more",0),
        ("infinity-tail","Infinity more",0),
        ("space-default","  [1] tail",0),
        ("space-index","  [1] tail",2),
        ("trail-space","[1]  ",0),
        ("unicode-start",'"😀" 42',0),
        ("unicode-resume",'"😀" 42',4),
        ("unicode-prefix","😀: [1]",3),
        ("unicode-escaped",'"\\ud83d\\ude00" {}',0),
        ("unicode-nested",'{"猫":"😀"} tail',0),
        ("empty","",0),
        ("bad-array","[1,]",0),
        ("bad-object","{",0),
        ("unterminated",'"unterminated',0),
        ("bad-escape",'"\\q"',0),
        ("bad-token","xyz",0),
        ("bad-line","\n[1,]",1),
    ):
        observe("raw-"+tag,lambda: json.JSONDecoder().raw_decode(s,idx))
    observe("raw-default",lambda: json.JSONDecoder().raw_decode("42 tail"))

def decode():
    for tag,s in (
        ("whitespace"," \t[1,2]\r\n"),
        ("extra","{} {}"),
        ("extra-unicode",'"😀" 42'),
        ("empty",""),
        ("space-only"," \t\n"),
        ("bom","\ufeff42"),
        ("newline-error","\n[1,]"),
        ("unicode-error",'["猫😀",\n?]'),
        ("strict-control",'"a\tb"'),
        ("literal-null","null"),
    ):
        observe("decode-"+tag,lambda: json.JSONDecoder().decode(s))
    observe("decode-nonstrict",lambda: json.JSONDecoder(strict=False).decode('"a\tb"'))
    observe("raw-bom",lambda: json.JSONDecoder().raw_decode("\ufeff42"))
    observe("decode-bytes-type",lambda: json.JSONDecoder().decode(b"{}"))
    observe("decode-int-type",lambda: json.JSONDecoder().decode(12))

def indices():
    for tag,s,idx in (
        ("negative","42",-1),("negative-large","42",-100),
        ("equal-length","42",2),("beyond","42",5),("beyond-line","1\n",8),
        ("unicode-beyond","😀\n",9),("true"," 42",True),("false","42",False),
        ("huge","42",2**100),("huge-negative","42",-2**100),
        ("str","42","0"),("float","42",0.0),("none","42",None),
        ("list","42",[]),("bytes-source",b"42",0),("int-source",42,0),
    ):
        observe("index-"+tag,lambda: json.JSONDecoder().raw_decode(s,idx))
    observe("index-keyword",lambda: json.JSONDecoder().raw_decode(idx=2,s=" 42 tail"))
    observe("ctor-positional",lambda: json.JSONDecoder(None))
    observe("ctor-unknown",lambda: json.JSONDecoder(unknown=True))

def integer(s):
    events.append(("int",s))
    return ("I",s)
def floating(s):
    events.append(("float",s))
    return ("F",s)
def constant(s):
    events.append(("constant",s))
    return ("C",s)
def object_hook(d):
    events.append(("object",list(d)))
    return d
def pairs_hook(pairs):
    events.append(("pairs",repr(pairs)))
    return pairs
def bad_hook(s):
    events.append(("raise",s))
    raise sentinel

class Hook:
    def __init__(self,name,on):
        self.name=name
        self.on=on
    def __bool__(self):
        events.append(("bool",self.name))
        return self.on
    def __call__(self,s):
        events.append(("call",self.name,s))
        return (self.name,s)

class Strict:
    def __bool__(self):
        events.append("strict-bool")
        return False

def hook_pairs():
    dec=json.JSONDecoder(object_hook=object_hook,object_pairs_hook=pairs_hook,
                         parse_int=integer,parse_float=floating,parse_constant=constant)
    return dec.raw_decode('{"x":1,"x":2,"child":{"v":-2.5e1},"special":NaN} trailing')

def hook_object():
    dec=json.JSONDecoder(object_hook=object_hook,parse_int=integer,parse_float=floating)
    return dec.decode('{"outer":{"a":1},"b":1.25}')

def truth_hooks():
    dec=json.JSONDecoder(parse_float=Hook("float",True),parse_int=Hook("int",False),
                         parse_constant=Hook("constant",True),strict=Strict())
    events.append("constructed")
    first=dec.raw_decode('[1,2.5,NaN,"a\tb"] tail')
    return first,dec.decode("[3,4.5,Infinity]")

def hooks():
    observe("hooks-pairs",hook_pairs,True)
    observe("hooks-object",hook_object,True)
    observe("hooks-token-raise",lambda: json.JSONDecoder(parse_int=bad_hook).raw_decode("12 tail"),True)
    observe("hooks-object-raise",lambda: json.JSONDecoder(object_hook=bad_hook).decode('{"a":1}'),True)
    observe("hooks-default-falsey",lambda: json.JSONDecoder(parse_int=0,parse_float=False,parse_constant="").decode("[2,2.5,NaN]"),True)
    observe("hooks-truth-order",truth_hooks,True)

current=None
def reentrant_int(s):
    events.append(("int",s))
    if s=="1":
        events.append(("nested",current.raw_decode('{"inside":2} tail')))
    return int(s)
def reentrant():
    global current
    def run():
        global current
        current=json.JSONDecoder(parse_int=reentrant_int,object_hook=object_hook)
        result=current.raw_decode('{"outer":1,"after":3} tail')
        return result,current.decode("4")
    observe("reentrant",run,True)

def metadata():
    def run():
        cls=json.JSONDecoder
        d=cls()
        saved=d.raw_decode
        print("meta","name",cls.__name__,cls.__module__,type(d).__name__,type(d).__module__)
        print("meta","identity",type(d) is cls,d.__class__ is cls,isinstance(d,cls))
        print("meta","saved-result",repr(saved("123 tail")))
        return saved("[1]{}"),d.decode("true")
    observe("metadata",run)

class Reader:
    def __init__(self,text):
        self.text=text
    def read(self):
        events.append("read")
        return self.text

class Writer:
    def __init__(self):
        self.chunks=[]
    def write(self,chunk):
        events.append(("write",chunk))
        self.chunks.append(chunk)
        return len(chunk)

class Record:
    pass

def default(value):
    events.append(("default",type(value).__name__))
    return {"record":7}

def load_control():
    return json.load(Reader('{"x":1,"x":2}'),parse_int=integer,object_pairs_hook=pairs_hook,object_hook=object_hook)
def dump_control():
    w=Writer()
    r=json.dump([Record(),2],w,default=default,sort_keys=True)
    return r,"".join(w.chunks)
def controls():
    observe("control-loads-pairs",lambda: json.loads('{"a":1,"a":2}',parse_int=integer,object_hook=object_hook,object_pairs_hook=pairs_hook),True)
    observe("control-loads-object",lambda: json.loads('{"outer":{"n":1.25},"z":NaN}',parse_float=floating,parse_constant=constant,object_hook=object_hook),True)
    observe("control-loads-raised",lambda: json.loads("2",parse_int=bad_hook),True)
    observe("control-loads-bom",lambda: json.loads("\ufeff42"))
    observe("control-loads-extra",lambda: json.loads("{} {}"))
    observe("control-dumps",lambda: json.dumps({"z":2,"a":[True,None,"猫"]},sort_keys=True,ensure_ascii=False))
    observe("control-dumps-default",lambda: json.dumps([Record(),1],default=default),True)
    observe("control-load",load_control,True)
    observe("control-dump",dump_control,True)
    observe("control-strict-false",lambda: json.loads('"a\tb"',strict=False))
group=sys.argv[1]
if group=="raw":
    raw()
elif group=="decode":
    decode()
elif group=="indices":
    indices()
elif group=="hooks":
    hooks()
elif group=="reentrant":
    reentrant()
elif group=="metadata":
    metadata()
elif group=="controls":
    controls()
else:
    raise ValueError("unknown group")
print("finished",group)

import sys

events=[]
problem=ValueError("iteration failed")
class Probe:
    def __init__(self, fail=False):
        self.fail=fail
        self.count=0
    def __iter__(self):
        events.append("iter")
        if self.fail:
            raise problem
        return self
    def __next__(self):
        events.append("next")
        if self.count==0:
            self.count=1
            return 3
        raise StopIteration
class Acc:
    def __add__(self, value):
        events.append(("add",value))
        return value
class Reflected:
    def __radd__(self, value):
        events.append(("radd",value))
        return 7

def emit(label, f):
    events.clear()
    try:
        v=f()
        print(label,"ok",type(v).__name__,repr(v))
    except Exception as exc:
        print(label,"error",type(exc).__name__,str(exc),exc is problem)
    print(label+":events",repr(events))

def touch(label,value):
    events.append(label)
    return value

def direct():
    emit("empty",lambda: sum())
    emit("one",lambda: sum([1,2]))
    emit("start_pos",lambda: sum([1],2))
    emit("start_kw",lambda: sum([1],start=2))
    emit("dup",lambda: sum(touch("src",Probe()),touch("pos",2),start=touch("kw",3)))
    emit("extra",lambda: sum(touch("src",Probe()),touch("p1",2),touch("p2",3)))
    emit("extra_kw",lambda: sum(touch("src",Probe()),touch("p1",2),touch("p2",3),start=touch("kw",4)))
    emit("unknown",lambda: sum(touch("src",Probe()),bad=touch("kw",2)))
    emit("posonly",lambda: sum(iterable=touch("src",Probe())))
    emit("only_start",lambda: sum(start=touch("kw",2)))
    emit("start_unknown",lambda: sum(touch("src",Probe()),start=touch("start",2),bad=touch("bad",3)))
    emit("extra_unknown",lambda: sum(touch("src",Probe()),touch("start",2),bad=touch("bad",3)))
    emit("invalid_iter_str",lambda: sum(11,""))
    emit("invalid_iter_bytes",lambda: sum(11,b""))
    emit("invalid_iter_bytearray",lambda: sum(11,bytearray()))
    emit("empty_str",lambda: sum([],"x"))
    emit("empty_bytes",lambda: sum([],b"x"))
    emit("empty_bytearray",lambda: sum([],bytearray(b"x")))
    emit("nonempty_str",lambda: sum(["a"],"x"))
    emit("nonempty_bytes",lambda: sum([b"a"],b"x"))
    emit("nonempty_bytearray",lambda: sum([bytearray(b"a")],bytearray(b"x")))
    emit("probe_str",lambda: sum(Probe(),""))
    emit("probe_bytes",lambda: sum(Probe(),b""))
    emit("probe_bytearray",lambda: sum(Probe(),bytearray()))
    emit("probe_bad_iter",lambda: sum(Probe(True),""))
    emit("probe_valid",lambda: sum(Probe(),2))
    emit("probe_valid_kw",lambda: sum(Probe(),start=2))
    emit("probe_bad_iter_valid",lambda: sum(Probe(True),2))
    marker=object()
    emit("empty_marker",lambda: sum([],marker) is marker)
    emit("empty_none",lambda: sum([],None) is None)
    emit("empty_true",lambda: sum([],True) is True)
    emit("empty_false",lambda: sum([],False) is False)
    emit("none_kw",lambda: sum([],start=None) is None)
    emit("true_kw",lambda: sum([],start=True) is True)
    emit("user_add",lambda: sum([4,5],Acc()))
    emit("user_radd",lambda: sum([Reflected(),2]))
    emit("wide",lambda: sum([2**100,3,-2**100],5))
    emit("range",lambda: sum(range(100)))
    emit("list",lambda: sum([1,2,3,4],10))
    emit("generator",lambda: sum((i for i in range(7)),3))
    emit("bool_values",lambda: sum([True,False,True]))

def alias():
    F=sum
    emit("empty",lambda: F())
    emit("one",lambda: F([1,2]))
    emit("start_pos",lambda: F([1],2))
    emit("start_kw",lambda: F([1],start=2))
    emit("dup",lambda: F(touch("src",Probe()),touch("pos",2),start=touch("kw",3)))
    emit("extra",lambda: F(touch("src",Probe()),touch("p1",2),touch("p2",3)))
    emit("extra_kw",lambda: F(touch("src",Probe()),touch("p1",2),touch("p2",3),start=touch("kw",4)))
    emit("unknown",lambda: F(touch("src",Probe()),bad=touch("kw",2)))
    emit("posonly",lambda: F(iterable=touch("src",Probe())))
    emit("only_start",lambda: F(start=touch("kw",2)))
    emit("start_unknown",lambda: F(touch("src",Probe()),start=touch("start",2),bad=touch("bad",3)))
    emit("extra_unknown",lambda: F(touch("src",Probe()),touch("start",2),bad=touch("bad",3)))
    emit("invalid_iter_str",lambda: F(11,""))
    emit("invalid_iter_bytes",lambda: F(11,b""))
    emit("invalid_iter_bytearray",lambda: F(11,bytearray()))
    emit("empty_str",lambda: F([],"x"))
    emit("empty_bytes",lambda: F([],b"x"))
    emit("empty_bytearray",lambda: F([],bytearray(b"x")))
    emit("nonempty_str",lambda: F(["a"],"x"))
    emit("nonempty_bytes",lambda: F([b"a"],b"x"))
    emit("nonempty_bytearray",lambda: F([bytearray(b"a")],bytearray(b"x")))
    emit("probe_str",lambda: F(Probe(),""))
    emit("probe_bytes",lambda: F(Probe(),b""))
    emit("probe_bytearray",lambda: F(Probe(),bytearray()))
    emit("probe_bad_iter",lambda: F(Probe(True),""))
    emit("probe_valid",lambda: F(Probe(),2))
    emit("probe_valid_kw",lambda: F(Probe(),start=2))
    emit("probe_bad_iter_valid",lambda: F(Probe(True),2))
    marker=object()
    emit("empty_marker",lambda: F([],marker) is marker)
    emit("empty_none",lambda: F([],None) is None)
    emit("empty_true",lambda: F([],True) is True)
    emit("empty_false",lambda: F([],False) is False)
    emit("none_kw",lambda: F([],start=None) is None)
    emit("true_kw",lambda: F([],start=True) is True)
    emit("user_add",lambda: F([4,5],Acc()))
    emit("user_radd",lambda: F([Reflected(),2]))
    emit("wide",lambda: F([2**100,3,-2**100],5))
    emit("range",lambda: F(range(100)))
    emit("list",lambda: F([1,2,3,4],10))
    emit("generator",lambda: F((i for i in range(7)),3))
    emit("bool_values",lambda: F([True,False,True]))

def controls():
    emit("empty_int",lambda:sum([],10**70))
    emit("empty_float",lambda:sum([],2.5))
    emit("float_exact",lambda:sum([1.5,2.5],1.0))
    emit("float_compensation_held",lambda:sum([1e16,1.0,-1e16]))
    emit("nested_gen",lambda:sum(i*i for i in range(14)))
    emit("range_neg",lambda:sum(range(8,-8,-2),20))
    emit("list_start",lambda:sum([[1],[2]],[]))
    emit("tuple_start",lambda:sum([(1,),(2,)],()))
if sys.argv[1]=="direct": direct()
elif sys.argv[1]=="alias": alias()
elif sys.argv[1]=="controls": controls()

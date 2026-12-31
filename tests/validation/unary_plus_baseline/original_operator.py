import sys
import operator as op
from functools import reduce

def emit(label, action):
    try:
        value=action()
        print(label, "ok", type(value).__name__, repr(value))
    except Exception as e:
        print(label, "error", type(e).__name__, str(e))

pairs = [
    ("sub", 7, 3), ("mul", 7, 3), ("truediv", 7, 2), ("floordiv", -7, 3),
    ("mod", -7, 3), ("pow", 2, 10), ("and_", 12, 5), ("or_", 12, 5),
    ("xor", 12, 5), ("lshift", 3, 5), ("rshift", -32, 2)
]
unary = [("neg", -3), ("pos", -3), ("invert", 7), ("inv", 7), ("abs", -3)]
aliases = [
    ("sub","__sub__"),("mul","__mul__"),("truediv","__truediv__"),("floordiv","__floordiv__"),
    ("mod","__mod__"),("pow","__pow__"),("and_","__and__"),("or_","__or__"),("xor","__xor__"),
    ("lshift","__lshift__"),("rshift","__rshift__"),("matmul","__matmul__"),
    ("isub","__isub__"),("imul","__imul__"),("itruediv","__itruediv__"),("ifloordiv","__ifloordiv__"),
    ("imod","__imod__"),("ipow","__ipow__"),("iand","__iand__"),("ior","__ior__"),("ixor","__ixor__"),
    ("ilshift","__ilshift__"),("irshift","__irshift__"),("imatmul","__imatmul__"),
    ("neg","__neg__"),("pos","__pos__"),("invert","__invert__"),("inv","__inv__"),("abs","__abs__")
]
inplace_names = ["isub","imul","itruediv","ifloordiv","imod","ipow","iand","ior","ixor","ilshift","irshift"]

events = []
marker = object()
class Left:
    def __sub__(self, other):
        events.append("left")
        return NotImplemented
    def __mul__(self, other):
        events.append("mul")
        return marker
    def __isub__(self, other):
        events.append("inplace")
        return NotImplemented
    def __neg__(self):
        events.append("neg")
        return marker
    def __pos__(self):
        events.append("pos")
        return marker
    def __invert__(self):
        events.append("invert")
        return marker
    def __abs__(self):
        events.append("abs")
        return marker
    def __matmul__(self, other):
        events.append("matrix")
        return marker
    def __imatmul__(self, other):
        events.append("imatrix")
        return marker
class Right:
    def __rsub__(self, other):
        events.append("reflected")
        return marker
class Bad:
    def __mul__(self, other):
        events.append("bad")
        raise ValueError("callback failed")
class Neither:
    def __sub__(self, other):
        events.append("neither")
        return NotImplemented

def inplace_syntax(name, a, b):
    if name=="isub": a-=b
    elif name=="imul": a*=b
    elif name=="itruediv": a/=b
    elif name=="ifloordiv": a//=b
    elif name=="imod": a%=b
    elif name=="ipow": a**=b
    elif name=="iand": a&=b
    elif name=="ior": a|=b
    elif name=="ixor": a^=b
    elif name=="ilshift": a<<=b
    elif name=="irshift": a>>=b
    elif name=="imatmul": a@=b
    return a

def binary_syntax(name,a,b):
    if name=="sub": return a-b
    if name=="mul": return a*b
    if name=="truediv": return a/b
    if name=="floordiv": return a//b
    if name=="mod": return a%b
    if name=="pow": return a**b
    if name=="and_": return a&b
    if name=="or_": return a|b
    if name=="xor": return a^b
    if name=="lshift": return a<<b
    if name=="rshift": return a>>b
    if name=="matmul": return a@b

def unary_syntax(name,a):
    if name=="neg": return -a
    if name=="pos": return +a
    if name=="invert" or name=="inv": return ~a
    if name=="abs": return abs(a)

def call_callback(label, action):
    events.clear()
    emit(label, action)
    print(label+":events", repr(events))

def group():
    category=sys.argv[1]
    if category=="numeric" or category=="syntax":
        functions = category=="numeric"
        for name,a,b in pairs:
            if functions: emit(name, lambda: getattr(op,name)(a,b))
            else: emit(name, lambda: binary_syntax(name,a,b))
        for i in range(len(pairs)):
            name=inplace_names[i]
            a,b=pairs[i][1],pairs[i][2]
            if functions: emit(name, lambda: getattr(op,name)(a,b))
            else: emit(name, lambda: inplace_syntax(name,a,b))
        for name,a in unary:
            if functions: emit(name, lambda: getattr(op,name)(a))
            else: emit(name, lambda: unary_syntax(name,a))
        for label,name,a,b in [
            ("wide_sub","sub",10**40,3),("wide_mul","mul",10**30,10**30),
            ("wide_shift","lshift",1,100),("float_mul","mul",1.5,2.0),
            ("float_sub","sub",2.5,1.0),("float_div","truediv",1.0,4.0),
            ("float_floor","floordiv",-7.5,2.0),("float_mod","mod",-7.5,2.0),
            ("negative_power","pow",2,-3),("bool_and","and_",True,False),
            ("bool_or","or_",False,True),("bool_xor","xor",True,True),
            ("complex_mul","mul",1+2j,3-4j),("complex_sub","sub",1+2j,3-4j),
            ("divzero","truediv",1,0),("floorzero","floordiv",1,0),("modzero","mod",1,0),
            ("negative_shift","lshift",1,-1)]:
            if functions: emit(label, lambda: getattr(op,name)(a,b))
            else: emit(label, lambda: binary_syntax(name,a,b))
    elif category=="alias_binding":
        for name,alias in aliases:
            emit(name+":alias", lambda: getattr(op,name) is getattr(op,alias))
        emit("inv_distinct", lambda: op.inv is op.invert)
        for name in ["mul","isub","neg","abs","matmul"]:
            emit(name+":empty", lambda: getattr(op,name)())
            emit(name+":too_many", lambda: getattr(op,name)(1,2,3))
            emit(name+":keyword", lambda: getattr(op,name)(a=1,b=2))
    elif category=="callbacks" or category=="callback_syntax":
        functions=category=="callbacks"
        l=Left()
        r=Right()
        if functions:
            call_callback("sub_reflect", lambda: op.sub(l,r) is marker)
            call_callback("isub_fallback", lambda: op.isub(l,r) is marker)
            call_callback("mul_return", lambda: op.mul(l,r) is marker)
            call_callback("neg_return", lambda: op.neg(l) is marker)
            call_callback("pos_return", lambda: op.pos(l) is marker)
            call_callback("invert_return", lambda: op.invert(l) is marker)
            call_callback("inv_return", lambda: op.inv(l) is marker)
            call_callback("abs_return", lambda: op.abs(l) is marker)
            call_callback("matrix_return", lambda: op.matmul(l,r) is marker)
            call_callback("imatrix_return", lambda: op.imatmul(l,r) is marker)
            call_callback("callback_error", lambda: op.mul(Bad(),r))
            call_callback("neither", lambda: op.sub(Neither(),Neither()))
        else:
            call_callback("sub_reflect", lambda: (l-r) is marker)
            call_callback("isub_fallback", lambda: inplace_syntax("isub",l,r) is marker)
            call_callback("mul_return", lambda: (l*r) is marker)
            call_callback("neg_return", lambda: (-l) is marker)
            call_callback("pos_return", lambda: (+l) is marker)
            call_callback("invert_return", lambda: (~l) is marker)
            call_callback("inv_return", lambda: (~l) is marker)
            call_callback("abs_return", lambda: abs(l) is marker)
            call_callback("matrix_return", lambda: (l@r) is marker)
            call_callback("imatrix_return", lambda: inplace_syntax("imatmul",l,r) is marker)
            call_callback("callback_error", lambda: Bad()*r)
            call_callback("neither", lambda: Neither()-Neither())
    elif category=="functional":
        emit("reduce_mul", lambda: reduce(op.mul,[2,3,4]))
        emit("reduce_or", lambda: reduce(op.or_,[1,2,4],0))
        emit("reduce_sub", lambda: reduce(op.sub,[20,3,4]))
        emit("map_neg", lambda: list(map(op.neg,[1,-2,3])))
        emit("map_mul", lambda: list(map(op.mul,[1,2,3],[4,5,6])))
        emit("map_abs", lambda: list(map(op.abs,[-1,2,-3])))
    elif category=="controls":
        emit("add", lambda: op.add(1,2))
        emit("iadd", lambda: op.iadd(1,2))
        emit("eq", lambda: op.eq(2,2))
        emit("ne", lambda: op.ne(2,3))
        emit("lt", lambda: op.lt(1,2))
        emit("le", lambda: op.le(2,2))
        emit("gt", lambda: op.gt(3,2))
        emit("ge", lambda: op.ge(2,2))
        emit("reduce_add", lambda: reduce(op.add,[1,2,3]))
        emit("map_add", lambda: list(map(op.add,[1,2],[3,4])))
        emit("itemgetter", lambda: op.itemgetter(1)((1,2,3)))
        emit("attrgetter", lambda: op.attrgetter("real")(3))
group()

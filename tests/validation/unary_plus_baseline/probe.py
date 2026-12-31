events=[]
marker=object()
boom=ValueError("pos callback failed")
class Plain:
    pass
class Pos:
    def __pos__(self):
        events.append("pos")
        return marker
    def __neg__(self):
        events.append("neg")
        return marker
    def __invert__(self):
        events.append("invert")
        return marker
    def __abs__(self):
        events.append("abs")
        return marker
class Child(Pos):
    pass
class Bad:
    def __pos__(self):
        events.append("bad")
        raise boom
class ReturnsNone:
    def __pos__(self):
        events.append("none")
        return None
class ReturnsNI:
    def __pos__(self):
        events.append("ni")
        return NotImplemented
def dynamic(x):
    return +x
def typed_int(x:int)->int:
    return +x
def typed_float(x:float)->float:
    return +x
def typed_bool(x:bool):
    return +x
def typed_complex(x:complex):
    return +x
def value(label,x,call):
    try:
        y=call(x)
        print("V",label,type(y).__name__,repr(y),y is x,sep="|")
    except Exception as e:
        print("V",label,"ERR",type(e).__name__,str(e),sep="|")
for label,x in (("int-small",7),("int-negative",-4),("int-wide",2**100),("float-negzero",-0.0),("float",3.25),("complex",1+2j),("bool-true",True),("bool-false",False),("none",None),("str","x")):
    value("dynamic-"+label,x,dynamic)
value("typed-int-small",7,typed_int)
value("typed-int-negative",-4,typed_int)
value("typed-int-wide",2**100,typed_int)
value("typed-float",3.25,typed_float)
value("typed-float-negzero",-0.0,typed_float)
value("typed-bool-true",True,typed_bool)
value("typed-bool-false",False,typed_bool)
value("typed-complex",1+2j,typed_complex)
print("L",type(+True).__name__,repr(+True),type(+False).__name__,repr(+False),sep="|")
def callback(label,op,expected):
    events.clear()
    try:
        y=op()
        print("C",label,"OK",y is expected,type(y).__name__,events,sep="|")
    except Exception as e:
        print("C",label,"ERR",type(e).__name__,str(e),e is boom,events,sep="|")
p=Pos()
child=Child()
shadow=Pos()
shadow.__pos__=lambda: None
def once():
    events.append("operand")
    return p
callback("direct",lambda: +p,marker)
callback("inherited",lambda: +child,marker)
callback("instance-shadow",lambda: +shadow,marker)
callback("operand-once",lambda: +once(),marker)
callback("raised",lambda: +Bad(),marker)
callback("plain",lambda: +Plain(),marker)
callback("none-result",lambda: +ReturnsNone(),None)
callback("notimplemented-result",lambda: +ReturnsNI(),NotImplemented)
callback("neg-control",lambda: -p,marker)
callback("invert-control",lambda: ~p,marker)
callback("abs-control",lambda: abs(p),marker)
print("K", -7,~7,abs(-7), -3.25,abs(-3.25),sep="|")

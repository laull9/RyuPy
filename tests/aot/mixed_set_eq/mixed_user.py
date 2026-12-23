events=[]
class Key:
    def __init__(self,label,value):
        self.label=label
        self.value=value
        self.fail=False
    def __hash__(self):
        events.append(("hash",self.label))
        if self.fail: raise RuntimeError("hash replay")
        return 7
    def __eq__(self,other):
        if isinstance(other,Key):
            events.append(("eq",self.label,other.label))
            return self.value==other.value
        events.append(("eq exact",self.label,other))
        return self.value==other

def show(tag,a,b,ne):
    events.clear()
    try:
        result=(a!=b) if ne else (a==b)
        print(tag,result,events)
    except (TypeError,NotImplementedError,RuntimeError) as error:
        print(tag,type(error).__name__,events)

a=Key("a",7)
b=Key("b",7)
left={a}
right=frozenset((b,))
a.fail=True
b.fail=True
show("set frozen eq",left,right,False)
show("frozen set eq",right,left,False)
show("set frozen ne",left,right,True)
show("frozen set ne",right,left,True)
show("size eq",left,frozenset(),False)
show("size ne",frozenset(),left,True)
show("empty eq",set(),frozenset(),False)
show("empty ne",set(),frozenset(),True)
show("exact left",left,frozenset((7,)),False)
show("exact right",right,{7},False)
r=Key("r",5)
s=Key("s",5)
l={(r,)}
f=frozenset(((s,),))
r.fail=True
s.fail=True
show("nested user",l,f,False)

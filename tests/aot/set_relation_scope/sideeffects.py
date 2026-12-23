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
        events.append(("eq",self.label,other.label))
        return self.value==other.value

def compare(tag,a,b,op):
    events.clear()
    try:
        if op==0: answer=a<=b
        elif op==1: answer=a>=b
        elif op==2: answer=a<b
        else: answer=a>b
        print(tag,answer,events)
    except (TypeError,NotImplementedError,RuntimeError) as error:
        print(tag,type(error).__name__,events)

a=Key("a",1)
b=Key("b",1)
left={a}
right={b}
a.fail=True
b.fail=True
compare("subset",left,right,0)
compare("superset",left,right,1)
compare("strict same size",left,right,2)
compare("large empty",left,set(),0)
compare("empty",set(),left,0)
compare("empty strict",set(),left,2)
compare("large empty GE",left,set(),1)
compare("self",left,left,0)
p=Key("p",1)
q=Key("q",2)
collide={p,q}
p.fail=True
q.fail=True
compare("collision self",collide,collide,0)
r=Key("r",1)
s=Key("s",1)
tuple_left={(r,)}
tuple_right={(s,)}
r.fail=True
s.fail=True
compare("nested hash",tuple_left,tuple_right,0)

if CASE == "ordinary_protocol":
    class Seq:
        def __init__(self):
            self.items=["a","b","c"]
            self.events=[]
        def __len__(self):
            self.events.append("len")
            return len(self.items)
        def __getitem__(self,i):
            self.events.append(("item",i))
            return self.items[i]
        def __iter__(self):
            self.events.append("forward")
            return iter(self.items)
    s=Seq()
    r=reversed(s)
    print("created",s.events)
    s.items[2]="C"
    s.items.append("D")
    print("first",next(r,"done"),s.events)
    s.items.insert(0,"X")
    print("second",next(r,"done"),s.events)
    print("third",next(r,"done"),s.events)
    print("exhausted",next(r,"done"),s.events)
    s.items.append("E")
    print("not-resurrected",next(r,"done"),s.events)
    class OnlySequence:
        def __init__(self):
            self.events=[]
        def __len__(self):
            self.events.append("len")
            return 2
        def __getitem__(self,i):
            self.events.append(i)
            return i+10
    o=OnlySequence()
    try:
        i=reversed(o)
        print("only-create",o.events)
        print("only-next",next(i,"done"),next(i,"done"),next(i,"done"),o.events)
    except Exception as e:
        print("only-error",type(e).__name__,str(e),o.events)
elif CASE == "ordinary_errors":
    class Seq:
        def __init__(self,kind):
            self.kind=kind
            self.events=[]
        def __len__(self):
            self.events.append("len")
            return 3
        def __getitem__(self,i):
            self.events.append(i)
            if i==1:
                if self.kind=="index":
                    raise IndexError("boundary")
                if self.kind=="stop":
                    raise StopIteration("boundary")
                raise RuntimeError("boundary")
            return i
        def __iter__(self):
            self.events.append("forward")
            return iter([0,1,2])
    for kind in ("index","stop","runtime"):
        s=Seq(kind)
        r=reversed(s)
        print(kind,"begin",next(r,"done"),s.events)
        try:
            print(kind,"middle",next(r,"done"))
        except Exception as e:
            print(kind,"error",type(e).__name__,str(e))
        print(kind,"terminal",next(r,"done"),s.events)
    class Negative:
        def __len__(self):
            return -1
        def __getitem__(self,i):
            return i
    class MissingLen:
        def __getitem__(self,i):
            return i
    for source in (Negative(),MissingLen()):
        try:
            reversed(source)
            print("length-unexpected")
        except Exception as e:
            print("length-error",type(e).__name__,str(e))
elif CASE == "list_live":
    a=["a","b","c"]
    r=reversed(a)
    a[2]="C"
    a.append("D")
    print("first",next(r,"done"))
    a.insert(0,"X")
    print("second",next(r,"done"),"third",next(r,"done"),"end",next(r,"done"))
    a.append("E")
    print("not-resurrected",next(r,"done"))
    b=[0,1,2,3]
    r=reversed(b)
    print("before-shrink",next(r,"done"))
    b.pop()
    b.pop()
    print("shrink",next(r,"done"))
    b.extend([7,8,9])
    print("not-resurrected-shrink",next(r,"done"))
    c=[1,2,3]
    r=list.__reversed__(c)
    c[2]=9
    print("root-descriptor",next(r,"done"),next(r,"done"),next(r,"done"),next(r,"done"))
elif CASE == "explicit_hooks":
    class Hook:
        def __init__(self):
            self.events=[]
        def __reversed__(self):
            self.events.append("reversed")
            return "real-result"
        def __len__(self):
            self.events.append("len")
            return 1
        def __getitem__(self,i):
            self.events.append("item")
            return i
    o=Hook()
    print("hook",reversed(o),o.events)
    class NoneHook:
        __reversed__=None
        def __len__(self):
            print("unexpected-len")
            return 2
        def __getitem__(self,i):
            print("unexpected-item")
            return i
    try:
        reversed(NoneHook())
    except Exception as e:
        print("none-hook",type(e).__name__,str(e))
    class ErrorHook:
        def __reversed__(self):
            raise RuntimeError("hook-body")
    try:
        reversed(ErrorHook())
    except Exception as e:
        print("error-hook",type(e).__name__,str(e))
elif CASE == "old_list_subclass":
    class L(list):
        pass
    x=L([1,2,3])
    r=reversed(x)
    x[2]=8
    x.append(4)
    print("old-subclass-live",next(r,"done"),next(r,"done"),next(r,"done"),next(r,"done"))
    x=L([1,2,3,4])
    r=reversed(x)
    print("old-subclass-before",next(r,"done"))
    x.pop()
    x.pop()
    print("old-subclass-shrink",next(r,"done"))
    x.extend([9,10])
    print("old-subclass-terminal",next(r,"done"))
elif CASE == "old_native":
    print("range",list(reversed(range(2,12,3))))
    print("tuple",list(reversed((1,"x",3))))
    print("text",list(reversed("a😀中")))
    print("bytes",list(reversed(b"abc")))
    print("dict",list(reversed({"x":1,"y":2,"z":3})))
    class D(dict):
        pass
    d=D({"a":1,"b":2,"c":3})
    print("old-dict-layout",list(reversed(d)),list(reversed(d.keys())))
    r=reversed(d)
    print("old-dict-before",next(r,"done"))
    d["z"]=4
    try:
        print("old-dict-after",next(r,"done"))
    except Exception as e:
        print("old-dict-error",type(e).__name__,str(e))
elif CASE == "element_live":
    from xml.etree.ElementTree import Element
    parent=Element("root")
    a=Element("a")
    b=Element("b")
    c=Element("c")
    parent.append(a)
    parent.append(b)
    parent.append(c)
    r=reversed(parent)
    print("element-stable",next(r).tag,next(r).tag,next(r).tag,next(r,None) is None)
    r=reversed(parent)
    parent.insert(0,Element("x"))
    first=next(r)
    print("element-live",first.tag,first is b)
    second=next(r)
    print("element-next",second.tag,second is a)
    print("element-third",next(r).tag,next(r,None) is None)
elif CASE == "nonsequence":
    events=[]
    def gen():
        for i in range(3):
            events.append(i)
            yield i
    g=gen()
    try:
        r=reversed(g)
        print("generator-accepted",next(r,"done"),events)
    except Exception as e:
        print("generator-rejected",type(e).__name__,str(e),events)
    print("generator-source",next(g,"done"),events)
    i=iter([10,20,30])
    try:
        r=reversed(i)
        print("iterator-accepted",next(r,"done"))
    except Exception as e:
        print("iterator-rejected",type(e).__name__,str(e))
    print("iterator-source",next(i,"done"))
    try:
        r=reversed({1,2,3})
        print("set-accepted",next(r,"done"))
    except Exception as e:
        print("set-rejected",type(e).__name__,str(e))
elif CASE == "metadata":
    from xml.etree.ElementTree import Element
    for label,source in (("list",[1,2,3]),("tuple",(1,2,3)),("range",range(3)),("text","abc"),("bytes",b"abc"),("element",Element("root"))):
        r=reversed(source)
        print(label,"type",type(r).__name__,iter(r) is r)
        try:
            print(label,"hint",r.__length_hint__())
        except Exception as e:
            print(label,"hint-error",type(e).__name__,str(e))

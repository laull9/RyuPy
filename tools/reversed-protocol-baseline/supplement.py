if CASE == "shadow":
    class Seq:
        def __init__(self):
            self.events=[]
        def __len__(self):
            self.events.append("type-len")
            return 3
        def __getitem__(self,i):
            self.events.append(("type-item",i))
            return i+10
        def __iter__(self):
            self.events.append("type-forward")
            return iter([10,11,12])
    s=Seq()
    s.__len__=lambda:99
    s.__getitem__=lambda i:88
    s.__reversed__=lambda:77
    print("existing-slots",len(s),s[2],s.events)
    s.events.clear()
    r=reversed(s)
    print("created",s.events)
    print("read",next(r,"done"),next(r,"done"),next(r,"done"),next(r,"done"),s.events)
elif CASE == "getattribute":
    class Seq:
        def __init__(self):
            self.events=[]
        def __getattribute__(self,name):
            if name in ("__len__","__getitem__","__iter__","__reversed__"):
                raise RuntimeError("instance lookup attempted")
            return object.__getattribute__(self,name)
        def __len__(self):
            self.events.append("len")
            return 2
        def __getitem__(self,i):
            self.events.append(("getitem",i))
            return i
        def __iter__(self):
            self.events.append("forward")
            return iter([0,1])
    s=Seq()
    print("direct-slots",len(s),s[0],s.events)
    s.events.clear()
    r=reversed(s)
    print("created",s.events)
    print("read",next(r,"done"),next(r,"done"),next(r,"done"),s.events)
elif CASE == "descriptor":
    class Getter:
        def __get__(self,obj,owner):
            obj.events.append(("get",owner is Seq))
            def bound(i):
                obj.events.append(("call",i))
                return obj.items[i]
            return bound
    class Seq:
        __getitem__=Getter()
        def __init__(self):
            self.items=["a","b"]
            self.events=[]
        def __len__(self):
            self.events.append("len")
            return len(self.items)
        def __iter__(self):
            self.events.append("forward")
            return iter(self.items)
    s=Seq()
    print("old-direct",s[1],s.events)
    s.events.clear()
    r=reversed(s)
    print("created",s.events)
    s.items[1]="B"
    print("read",next(r,"done"),next(r,"done"),next(r,"done"),s.events)
elif CASE == "rebind":
    class Seq:
        def __init__(self):
            self.events=[]
        def __len__(self):
            self.events.append("len")
            return 3
        def __getitem__(self,i):
            self.events.append(("old",i))
            return i
        def __iter__(self):
            self.events.append("forward")
            return iter([0,1,2])
    def newer(self,i):
        self.events.append(("new",i))
        return i+100
    def newlen(self):
        self.events.append("late-len")
        return 0
    s=Seq()
    r=reversed(s)
    print("first",next(r,"done"),s.events)
    Seq.__getitem__=newer
    Seq.__len__=newlen
    print("old-existing-direct",s[1])
    print("later",next(r,"done"),next(r,"done"),next(r,"done"),s.events)
elif CASE == "slot_errors":
    class NoneItem:
        __getitem__=None
        def __len__(self):
            print("none-item-len")
            return 1
    class NoneLen:
        __len__=None
        def __getitem__(self,i):
            return i
    class NoLen:
        def __getitem__(self,i):
            return i
    class Negative:
        def __getitem__(self,i):
            return i
        def __len__(self):
            return -1
    class NoItem:
        def __len__(self):
            print("no-item-len")
            return 2
        def __iter__(self):
            print("no-item-forward")
            return iter([7,8])
    for label,obj in (("none-item",NoneItem()),("none-len",NoneLen()),("no-len",NoLen()),("negative",Negative()),("no-item",NoItem())):
        try:
            r=reversed(obj)
            print(label,"constructed")
        except Exception as e:
            print(label,"construct-error",type(e).__name__,str(e))
            continue
        try:
            print(label,"read",next(r,"done"))
        except Exception as e:
            print(label,"read-error",type(e).__name__,str(e))
        print(label,"terminal",next(r,"done"))
elif CASE == "reentrant":
    class Seq:
        def __init__(self,mode):
            self.events=[]
            self.mode=mode
            self.inside=False
            self.error=RuntimeError("shared")
        def __len__(self):
            self.events.append("len")
            return 3
        def __iter__(self):
            self.events.append("forward")
            return iter([0,1,2])
        def __getitem__(self,i):
            self.events.append(("item",i,self.inside))
            if self.inside:
                if self.mode=="stop":
                    raise IndexError("nested end")
                if self.mode=="error":
                    raise self.error
                return i
            if self.mode=="outer-error":
                raise self.error
            self.inside=True
            try:
                value=next(self.r,"done")
                self.events.append(("nested",value))
            except RuntimeError as e:
                self.events.append(("nested-identity",e is self.error))
            self.inside=False
            return i
        def close(self):
            self.events.append("close")
    for mode in ("normal","stop","error","outer-error"):
        s=Seq(mode)
        s.r=reversed(s)
        try:
            print(mode,"first",next(s.r,"done"))
        except RuntimeError as e:
            print(mode,"outer-error-identity",e is s.error)
        try:
            print(mode,"second",next(s.r,"done"))
        except RuntimeError as e:
            print(mode,"second-error-identity",e is s.error)
        print(mode,"end",next(s.r,"done"),s.events)
elif CASE == "native_ancestor":
    from datetime import tzinfo
    class NativeDerived(tzinfo):
        def __len__(self):
            return 2
        def __getitem__(self,i):
            return i+10
        def __iter__(self):
            return iter([40,41])
    class Ordinary:
        def __len__(self):
            return 2
        def __getitem__(self,i):
            return i+10
        def __iter__(self):
            return iter([40,41])
    class Child(Ordinary):
        pass
    for label,s in (("native-ancestor",NativeDerived()),("ordinary-descendant",Child())):
        r=reversed(s)
        print(label,next(r,"done"),next(r,"done"),next(r,"done"))
elif CASE == "list_identity":
    class L(list):
        pass
    x=[1,2,3]
    a=reversed(x)
    b=list.__reversed__(x)
    c=reversed(L([1,2,3]))
    print("actual-types",type(a).__name__,type(b).__name__,type(c).__name__,type(a) is type(b),type(b) is type(c))
    print("iter-self",iter(a) is a,iter(b) is b,iter(c) is c)
    x[2]=9
    print("both-read",next(a,"done"),next(b,"done"))
    booleans=[True]*3
    r=reversed(booleans)
    booleans[2]=False
    print("bool-backing",next(r,"done"),next(r,"done"),next(r,"done"),next(r,"done"))

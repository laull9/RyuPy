if CASE == "values":
    import operator
    from operator import itemgetter
    print("same",operator.itemgetter is itemgetter)
    f=itemgetter(1)
    print("one",f([3,4,5]),f((3,4,5)),f("abc"),f(b"abc"))
    print("negative",itemgetter(-1)([3,4,5]))
    print("repeat",itemgetter(2,0,2)((3,4,5)))
    print("map",itemgetter("b","a","b")({"a":1,"b":2}))
    print("tuple key",itemgetter((1,2))({(1,2):"tuple key"}))
    print("slice",itemgetter(slice(1,None,2))([0,1,2,3,4]))
    rows=[(2,"a"),(1,"b"),(2,"c")]
    rows.sort(key=itemgetter(0),reverse=True)
    print("sort",rows)
elif CASE == "order_identity":
    from operator import itemgetter
    key=["first"]
    log=[]
    class Receiver:
        def __getitem__(self,k):
            log.append(k)
            if k is key:
                print("key",k)
                return k
            if k=="fail":
                raise ValueError("sentinel")
            return k
    obj=Receiver()
    f=itemgetter(key)
    print("construction",len(log))
    key.append("changed")
    print("identity",f(obj) is key,len(log),log[0] is key)
    print("multi",itemgetter("a","b","a")(obj),log)
    log.clear()
    try:
        itemgetter("first","fail","never")(obj)
    except ValueError as e:
        print("error",str(e),log)
elif CASE == "metadata":
    import operator
    from operator import itemgetter
    f=itemgetter(1)
    g=itemgetter("a","b")
    print("repr",repr(f),repr(g),str(f))
    print("type",type(f) is itemgetter,type(f).__module__,type(f).__name__,type(f).__qualname__,type(f).__bases__==(object,))
    print("call",f.__call__([2,3]),f.__call__.__self__ is f, itemgetter.__call__(f,[2,3]))
    print("slot",type(f.__call__).__name__,type(itemgetter.__call__).__name__,itemgetter.__call__.__objclass__ is itemgetter)
    cls,args=g.__reduce__()
    print("reduce",cls is itemgetter,args,cls(*args)({"a":7,"b":8}))
    key=["x"]
    h=itemgetter(key)
    before=repr(h)
    key.append("y")
    cls,args=h.__reduce__()
    print("live",before,repr(h),args[0] is key)
elif CASE == "errors":
    from operator import itemgetter
    f=itemgetter(0)
    def check(label,fn):
        try:
            print(label,"ok",fn())
        except Exception as e:
            print(label,type(e).__name__,str(e))
    check("construct empty",lambda:itemgetter())
    check("construct kw",lambda:itemgetter(item=0))
    check("call empty",lambda:f())
    check("call extra",lambda:f([1],[2]))
    check("call kw",lambda:f(obj=[1]))
    check("non subscriptable",lambda:f(3))
    check("out of range",lambda:f([]))
    check("missing key",lambda:itemgetter("x")({}))
    check("wrong index",lambda:itemgetter("x")([1]))
    check("bad slot",lambda:itemgetter.__call__(1,[1]))
elif CASE == "old_guards":
    import operator
    from operator import attrgetter
    class Row:
        def __init__(self,x,y):
            self.x=x
            self.y=y
    a=Row(2,"a")
    b=Row(1,"b")
    c=Row(2,"c")
    rows=[a,b,c]
    rows.sort(key=attrgetter("x"),reverse=True)
    print("sort",[(r.x,r.y) for r in rows])
    f=attrgetter("x","y")
    print("attr",f(a),repr(f),type(f) is operator.attrgetter)
    print("old index",[(2,"a"),(1,"b")][1][0])

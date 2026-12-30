if CASE == "finite":
    lo=-9223372036854775808
    hi=9223372036854775807
    for label,source in (("ascending",range(2,12,3)),("descending",range(12,2,-3)),("cross-zero",range(-7,8,3)),("empty-up",range(5,1)),("empty-down",range(1,5,-1)),("single",range(5,6)),("bool",range(False,True)),("min-step",range(hi,lo,lo)),("wide-small-count",range(lo,hi,hi)),("min-near",range(lo,lo+4)),("max-near",range(hi-4,hi)),("min-empty",range(lo,hi,lo))):
        a=reversed(source)
        b=reversed(source)
        print(label,len(source),list(source),iter(a) is a,a is b,list(a),list(b),next(a,"done"),next(a,"done"))
elif CASE == "prefix":
    for n in (32,16384):
        source=range(n)
        a=reversed(source)
        b=reversed(source)
        print("constructed",n,iter(a) is a,a is b)
        print("first-two",next(a),next(a),next(b),next(b),source[0],len(source))
elif CASE == "errors":
    class Index:
        def __index__(self):
            return 2
    for label,make in (("zero",lambda:range(1,4,0)),("float",lambda:range(1.5)),("index",lambda:range(Index())),("big-offset",lambda:range(2**70,2**70+3)),("big-step",lambda:range(0,5,2**70)),("bad-reverse-arg",lambda:None)):
        try:
            if label=="bad-reverse-arg":
                reversed()
            else:
                r=make()
                print(label,"constructed",list(reversed(r)))
        except Exception as e:
            print(label,type(e).__name__,str(e))
elif CASE == "range_metadata":
    source=range(5)
    f=iter(source)
    r=reversed(source)
    print("forward",type(f).__name__,iter(f) is f)
    print("reverse",type(r).__name__,iter(r) is r,type(f) is type(r))
    for label,it in (("forward",f),("reverse",r)):
        try:
            print(label,"hint",it.__length_hint__())
        except Exception as e:
            print(label,"hint-error",type(e).__name__,str(e))
    try:
        print("root",list(range.__reversed__(source)))
    except Exception as e:
        print("root-error",type(e).__name__,str(e))

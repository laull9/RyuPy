if CASE == "range_integer":
    for label,source,indices in (("ascending",range(2,12,3),(0,1,3,-1,-4,4,-5,False,True,2**100,-2**100)),("descending",range(12,2,-3),(0,2,-1,-4,4,-5)),("empty",range(5,1),(0,-1,False)),("cross",range(-7,8,3),(0,4,-5,5,-6))):
        for i in indices:
            try:
                print(label,i,"value",source[i],type(source[i]).__name__)
            except Exception as e:
                print(label,i,"error",type(e).__name__,str(e))
elif CASE == "range_signed_edges":
    lo=-9223372036854775808
    hi=9223372036854775807
    for label,source,indices in (("min-step",range(hi,lo,lo),(0,1,-1,-2,2,-3)),("wide-small-count",range(lo,hi,hi),(0,1,2,-1,-2,-3,3,-4)),("near-min",range(lo,lo+3),(0,-1,-3,3)),("near-max",range(hi-3,hi),(0,-1,-3,3))):
        for i in indices:
            try:
                print(label,i,"value",source[i])
            except Exception as e:
                print(label,i,"error",type(e).__name__,str(e))
elif CASE == "range_wide_index":
    # No iteration, reversal, materialization or length-dependent allocation.
    lo=-9223372036854775808
    hi=9223372036854775807
    n=2**64-1
    for label,source in (("wide-up",range(lo,hi)),("wide-down",range(hi,lo,-1))):
        try:
            print(label,"len",len(source))
        except OverflowError as e:
            print(label,"len-overflow",str(e))
        for i in (0,-1,2**63-1,2**63,2**63+1,n-1,-n,-n+1,n,-n-1,2**100,-2**100):
            try:
                print(label,i,"value",source[i])
            except Exception as e:
                print(label,i,"error",type(e).__name__,str(e))
elif CASE == "held_key_protocol":
    events=[]
    class Index:
        def __index__(self):
            events.append("index")
            return 1
    class Bad:
        def __index__(self):
            events.append("bad-index")
            raise RuntimeError("shared")
    source=range(3)
    for label,key in (("slice",slice(None,None,-1)),("float",1.0),("string","1"),("none",None),("user-index",Index()),("user-error",Bad())):
        try:
            print(label,"value",source[key])
        except Exception as e:
            print(label,"error",type(e).__name__,str(e))
    print("events",events)
elif CASE == "held_mutation_metadata":
    r=range(3)
    try:
        print("instance",r.__getitem__(0))
    except Exception as e:
        print("instance-error",type(e).__name__,str(e))
    try:
        print("root",range.__getitem__(r,0))
    except Exception as e:
        print("root-error",type(e).__name__,str(e))
    try:
        r[0]=7
    except Exception as e:
        print("assign-error",type(e).__name__,str(e))
    try:
        del r[0]
    except Exception as e:
        print("delete-error",type(e).__name__,str(e))
    try:
        print("constructor",range(2**70,2**70+1))
    except Exception as e:
        print("constructor-error",type(e).__name__,str(e))
    print("old-forward",list(r),len(r))
elif CASE == "old_collection_index":
    a=[10,20,30]
    b=(10,20,30)
    d={0:"zero",1:"one",-1:"negative"}
    print("values",a[0],a[-1],b[0],b[-1],d[False],d[-1])
    print("slices",a[1:],b[:2])
    for label,source in (("list",a),("tuple",b)):
        try:
            print(label,source[8])
        except Exception as e:
            print(label,type(e).__name__,str(e))

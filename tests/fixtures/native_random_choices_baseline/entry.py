import random
import sys

def emit(label,population,k,mode=0,weights=None,seed=42):
    r=random.Random(seed)
    before=repr(population)
    wb=repr(weights)
    try:
        if mode==0:
            v=r.choices(population,k=k)
        elif mode==1:
            v=r.choices(population,weights,k=k)
        elif mode==2:
            v=r.choices(population,cum_weights=weights,k=k)
        elif mode==3:
            v=r.choices(population)
        elif mode==4:
            v=r.choices(population,weights,cum_weights=weights,k=k)
        else:
            v=r.choices(population,weights)
        print(label,"ok",type(v).__name__,repr(v),repr(population)==before,repr(weights)==wb)
    except Exception as exc:
        print(label,"error",type(exc).__name__,str(exc),repr(population)==before,repr(weights)==wb)
    print(label+":post",r.getrandbits(37),repr(r.random()))

def ordinary():
    emit("default",[1,2,3],1,3)
    emit("equal_list",[1,2,3],8)
    emit("equal_tuple",("a","b","c"),8)
    emit("equal_range",range(-20,50,3),10)
    emit("equal_large",range(1000000000000),6)
    emit("equal_zero",[1,2,3],0)
    emit("equal_negative",[1,2,3],-2)
    emit("duplicates",[[1],[2],[1]],8)
    emit("seed_negative",range(100),8,seed=-17)
    emit("seed_wide",range(100),8,seed=2**80+3)
    emit("seed_text",range(100),8,seed="choices")
    emit("weighted_int",["a","b","c"],10,1,[1,2,5])
    emit("weighted_zero",["a","b","c"],8,1,[0,1,0])
    emit("weighted_tuple",("a","b","c"),8,1,(2,1,3))
    emit("weighted_range",range(3),8,1,range(1,4))
    emit("weighted_wide",["a","b","c"],8,1,[2**53+1,2**53+3,2**53-1])
    emit("weighted_huge",["a","b","c"],8,1,[2**100,2**99,2**101])
    emit("cumulative_int",["a","b","c"],10,2,[1,3,8])
    emit("cumulative_zero",["a","b","c"],8,2,[0,1,1])
    emit("cumulative_wide",["a","b","c"],8,2,[2**53+1,2**54+4,3*2**53+3])
    emit("float_relative",["a","b","c"],10,1,[0.1,0.2,0.7])
    emit("float_binary",["a","b","c"],10,1,[0.125,0.25,0.625])
    emit("float_small",["a","b"],10,1,[5e-324,1e-323])
    emit("float_large",["a","b"],10,1,[1e307,2e307])
    emit("float_zero",["a","b","c"],8,1,[0.0,1.0,0.0])
    emit("float_cumulative",["a","b","c"],10,2,[0.1,0.3,1.0])
    emit("weighted_zero_k",["a","b"],0,1,[1,2])
    emit("weighted_negative_k",["a","b"],-1,1,[0.1,0.9])

def errors():
    emit("empty_equal",[],1)
    emit("empty_zero",[],0)
    emit("length_mismatch",["a","b"],3,1,[1])
    emit("cum_mismatch",["a","b"],3,2,[1])
    emit("both",["a","b"],3,4,[1,2])
    emit("weights_zero",["a","b"],3,1,[0,0])
    emit("cum_zero",["a","b"],3,2,[0.0,0.0])
    emit("float_k",["a","b"],2.0)
    emit("string_k",["a","b"],"2")
    emit("positional_k",["a","b"],3,5,3)
    emit("weight_overflow",["a","b"],3,1,[1e308,1e308])
    emit("weight_nan",["a","b"],3,1,[float("nan"),1.0])
    emit("cum_inf",["a","b"],3,2,[1.0,float("inf")])
    emit("int_overflow",["a","b"],3,1,[2**1024,1])

def ownership():
    marker=[]
    source=[marker,[2],marker]
    r=random.Random(17)
    try:
        f=r.choices
        a=f(source,weights=[1,0,1],k=5)
        b=f(source,weights=[1,0,1],k=5)
        same=0
        for x in a:
            if x is marker:
                same+=1
        a.append("changed")
        print("identity","ok",a is not b,a is not source,same,repr(b),repr(source))
    except Exception as exc:
        print("identity","error",type(exc).__name__,str(exc),repr(source))
    print("identity:post",r.getrandbits(37),repr(r.random()))
    one=random.Random(123)
    two=random.Random(123)
    try:
        a=one.choices(population=range(1000),k=8)
        b=two.choices(population=range(1000),k=8)
        print("repeat","ok",a==b,a is not b,repr(a))
    except Exception as exc:
        print("repeat","error",type(exc).__name__,str(exc))
    print("repeat:post",one.getrandbits(37),two.getrandbits(37),repr(one.random()),repr(two.random()))
    random.seed(55)
    r=random.Random(55)
    try:
        f=random.choices
        a=f(range(100),k=5)
        b=r.choices(range(100),k=5)
        print("module","ok",a==b,repr(a),repr(b))
    except Exception as exc:
        print("module","error",type(exc).__name__,str(exc))
    print("module:post",random.getrandbits(37),r.getrandbits(37),repr(random.random()),repr(r.random()))

def controls():
    r=random.Random(42)
    print("bits",r.getrandbits(37),repr(r.random()))
    r.seed(42)
    print("sample_pool",repr(r.sample(range(21),5)),r.getrandbits(37))
    r.seed(42)
    print("sample_sparse",repr(r.sample(range(1000000000000),8)),r.getrandbits(37))
    r.seed(42)
    print("sample_counts",repr(r.sample(["red","blue"],5,counts=[4,2])),r.getrandbits(37))
    r.seed(42)
    values=list(range(10))
    r.shuffle(values)
    print("shuffle",repr(values),r.choice("abcd"),r.getrandbits(32))
    random.seed(42)
    print("module_random",repr(random.random()),random.getrandbits(37))

group=sys.argv[1]
if group=="ordinary":
    ordinary()
elif group=="errors":
    errors()
elif group=="ownership":
    ownership()
elif group=="controls":
    controls()

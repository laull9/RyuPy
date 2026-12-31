import random
import sys

def emit_case(label,population,k,seed=42,weighted=False,counts=None):
    r=random.Random(seed)
    before=repr(population)
    counts_before=repr(counts)
    try:
        if weighted:
            result=r.sample(population,k,counts=counts)
        else:
            result=r.sample(population,k)
        print(label,"ok",type(result).__name__,repr(result),repr(population)==before,repr(counts)==counts_before)
    except Exception as exc:
        print(label,"error",type(exc).__name__,str(exc),repr(population)==before,repr(counts)==counts_before)
    print(label+":post",r.getrandbits(37),repr(r.random()))

def ordinary():
    emit_case("empty",[],0)
    emit_case("zero",[1,2,3],0)
    emit_case("one",[1,2,3],1)
    emit_case("full",[1,2,3,4],4)
    emit_case("tuple",("a","b","c","d"),3)
    emit_case("duplicates",[1,1,2,2,3],4)
    emit_case("unhashable",[[1],[2],[1]],3)
    emit_case("stepped_range",range(-10,30,3),7)
    emit_case("reverse_range",range(50,-50,-4),8)
    emit_case("bool_true",[11,22,33],True)
    emit_case("bool_false",[11,22,33],False)
    emit_case("seed_zero",range(100),10,0)
    emit_case("seed_negative",range(100),10,-17)
    emit_case("seed_wide",range(100),10,2**80+3)
    emit_case("seed_string",range(100),10,"reproducible")
    emit_case("k5_pool",range(21),5)
    emit_case("k5_selected",range(22),5)
    emit_case("k6_pool",range(85),6)
    emit_case("k6_selected",range(86),6)
    emit_case("k22_pool",range(277),22)
    emit_case("k22_selected",range(278),22)
    emit_case("large_range",range(10000000),60)
    emit_case("huge_range",range(1000000000000),8)
    emit_case("large_negative_range",range(1000000000000,-1000000000000,-1000),8)

def counts_cases():
    emit_case("weighted",["red","blue"],5,weighted=True,counts=[4,2])
    emit_case("weighted_tuple",("a","b","c"),4,weighted=True,counts=(2,0,4))
    emit_case("weighted_range",range(3),3,weighted=True,counts=[1,1,2])
    emit_case("weighted_dup",["a","a","b"],5,weighted=True,counts=[2,2,2])
    emit_case("weighted_zero_sample",["a","b"],0,weighted=True,counts=[2,3])
    emit_case("counts_none",[1,2,3],2,weighted=True,counts=None)
    emit_case("counts_empty_zero",[],0,weighted=True,counts=[])
    emit_case("counts_zero_zero",["a","b"],0,weighted=True,counts=[0,0])
    emit_case("counts_zero_one",["a","b"],1,weighted=True,counts=[0,0])
    emit_case("counts_wrong_len",["a","b"],1,weighted=True,counts=[2])
    emit_case("counts_float",["a","b"],1,weighted=True,counts=[1.5,2])
    emit_case("counts_negative_total",["a","b"],1,weighted=True,counts=[-2,-1])
    emit_case("counts_k_too_big",["a","b"],4,weighted=True,counts=[1,2])
    emit_case("counts_huge_total",["a","b"],5,weighted=True,counts=[1000000000000,2000000000000])

def errors():
    emit_case("negative_k",[1,2,3],-1)
    emit_case("oversize_k",[1,2,3],4)
    emit_case("empty_oversize",[],1)
    emit_case("float_k",[1,2,3],2.0)
    emit_case("string_k",[1,2,3],"2")
    emit_case("huge_k",range(10),2**80)
    # held custom k/index objects, subclass/foreign/bytes/layout and set version behavior deliberately excluded

def ownership():
    r=random.Random(17)
    marker=[]
    other=[2]
    source=[marker,other,marker]
    try:
        fn=r.sample
        a=fn(source,3)
        b=fn(source,3)
        same=0
        for item in a:
            if item is marker:
                same+=1
        a.append("changed")
        print("identity","ok",a is not source,b is not a,same,repr(a),repr(b),repr(source))
    except Exception as exc:
        print("identity","error",type(exc).__name__,str(exc),repr(source))
    print("identity:post",r.getrandbits(37),repr(r.random()))
    one=random.Random(123)
    two=random.Random(123)
    try:
        a=one.sample(population=range(1000),k=8)
        b=two.sample(population=range(1000),k=8)
        print("repeat","ok",a==b,a is not b,repr(a))
    except Exception as exc:
        print("repeat","error",type(exc).__name__,str(exc))
    print("repeat:post",one.getrandbits(37),two.getrandbits(37),repr(one.random()),repr(two.random()))
    random.seed(55)
    individual=random.Random(55)
    try:
        fn=random.sample
        a=fn(range(100),5)
        b=individual.sample(range(100),5)
        print("module","ok",a==b,repr(a),repr(b))
    except Exception as exc:
        print("module","error",type(exc).__name__,str(exc))
    print("module:post",random.getrandbits(37),individual.getrandbits(37),repr(random.random()),repr(individual.random()))

def controls():
    r=random.Random(42)
    print("bits",r.getrandbits(0),r.getrandbits(1),r.getrandbits(31),r.getrandbits(32),r.getrandbits(37))
    print("random",repr(r.random()),repr(r.random()))
    r.seed(42)
    print("ranges",r.randrange(16),r.randrange(-100,100,7),r.randrange(100,-100,-9),r.randint(-9,9))
    r.seed(42)
    values=list(range(10))
    r.shuffle(values)
    print("shuffle",repr(values),r.choice("abcd"),r.getrandbits(32))
    random.seed(42)
    r=random.Random(42)
    print("shared1",repr(random.random()),repr(r.random()))
    random.seed(7)
    print("shared2",repr(random.random()),repr(r.random()))
    r.seed(17)
    for i in range(625):
        r.getrandbits(32)
    print("rollover",r.getrandbits(32),r.getrandbits(37))
    r.seed("雪")
    print("string",repr(r.random()),r.getrandbits(37))

group=sys.argv[1]
if group=="ordinary":
    ordinary()
elif group=="counts":
    counts_cases()
elif group=="errors":
    errors()
elif group=="ownership":
    ownership()
elif group=="controls":
    controls()

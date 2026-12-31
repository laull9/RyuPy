from pathlib import Path
import sys
p=Path(sys.argv[1])
def rows(label):
    assert (p/f"{label}.rc").read_text().strip()=="0",label
    assert not (p/f"{label}.err").read_bytes(),label
    return (p/f"{label}.out").read_text().splitlines()
cp39_errors=[
    (15,"float_k error TypeError 'float' object cannot be interpreted as an integer True True","float_k error TypeError integer argument expected, got float True True"),
    (21,"weight_overflow error ValueError Total of weights must be finite True True","weight_overflow ok list ['b', 'b', 'b'] True True"),
    (22,"weight_overflow:post 15631219101 0.025010755222666936","weight_overflow:post 18138552030 0.7364712141640124"),
    (23,"weight_nan error ValueError Total of weights must be finite True True","weight_nan ok list ['b', 'b', 'b'] True True"),
    (24,"weight_nan:post 15631219101 0.025010755222666936","weight_nan:post 18138552030 0.7364712141640124"),
    (25,"cum_inf error ValueError Total of weights must be finite True True","cum_inf ok list ['b', 'b', 'b'] True True"),
    (26,"cum_inf:post 15631219101 0.025010755222666936","cum_inf:post 18138552030 0.7364712141640124"),
]
total=0
for group,n in (("ordinary",56),("errors",28),("ownership",6),("controls",6)):
    raw={arm:rows(group+"-"+arm) for arm in ("cp39","cp312","jit0","jit1","onefile")}
    assert all(len(r)==n for r in raw.values()),(group,{k:len(v) for k,v in raw.items()})
    split=[(i,a,b) for i,(a,b) in enumerate(zip(raw["cp312"],raw["cp39"]),1) if a!=b]
    assert split==(cp39_errors if group=="errors" else []),(group,split)
    for arm in ("jit0","jit1","onefile"):
        assert raw[arm]==raw["cp312"],(group,arm,[(i,a,b) for i,(a,b) in enumerate(zip(raw["cp312"],raw[arm]),1) if a!=b])
        print("STRICT",group,arm,n,"raw exact CP312")
    total+=n
assert total==96
assert (p/"onefile-build.rc").read_text().strip()=="0"
print("STRICT_TOTAL",total,"CP39 literal version differences",len(cp39_errors))

"""RSS-only actual application qualification; exact original non-steady gate."""
import hashlib,json,pathlib,random,statistics,sys,subprocess,os
from screen import check
P=pathlib.Path;out=P(sys.argv[1]);data=P(sys.argv[2]);oracle=P(sys.argv[3]);med=statistics.median
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files(p):return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
LABELS="CRcr"
ORDERS=tuple("".join(LABELS[(x+k)%4] for x in (0,1,3,2)) for k in range(4))
assert len(set((a,b) for s in ORDERS for a,b in zip(s,s[1:])))==12
assert all(sorted(s)==sorted(LABELS) for s in zip(*ORDERS))
def schedule(N):
    # Four scored exposures: original, N,2N,3N per complete block. 1x driver checks outside.
    return [[(x*N,ORDERS[(k+x)%4]) for x in [(i+k)%4 for i in (0,1,3,2)]] for k in range(12)]
def stable(r):
    return len(r)>0 and min(r)>0 and max(r)<=min(r)*1.05
def interval(v):
    rng=random.Random(20261214)
    boot=sorted(med(rng.choices(v,k=len(v))) for _ in range(2000))
    return [boot[49],boot[1949]]
def gate(rows,N,metric,quiet,steady):
    # A/A tested BEFORE combining duplicate labels. No outlier removal.
    reasons=[]
    if not quiet:reasons.append('host')
    doses=(N,N*2,N*3) if steady else (0,)
    def series(label,n):return [r[n][label][metric] for r in rows]
    def split(v,flag):
        return [med(x for x,b in zip(v,flag) if b==t) for t in (True,False)]
    def drift(v,n):
        return stable([med(v[:6]),med(v[6:])]) and stable(split(v,[
         list(r[n]).index('C')<list(r[n]).index('R') for r in rows]))
    for n in doses:
        for arm in "CR":
            a,b=series(arm,n),series(arm.lower(),n)
            if min(a+b)<(10000 if metric!='hwm_kib' else 1):
                reasons.append(f'{arm}/{n}:floor')
                continue
            if not stable([1,med(x/y for x,y in zip(a,b))]):reasons.append(f'{arm}/{n}:AA')
            if not all(drift(z,n) for z in (a,b)):reasons.append(f'{arm}/{n}:drift')
        if min(series('C',n))>0 and not drift([x/y for x,y in zip(series('R',n),series('C',n))],n):
            reasons.append(f'{n}:ratio-drift')
    def pair(label):
        if not steady:return series(label,0)
        a,b,c=[series(label,n) for n in doses]
        x=[(j-i)/N for i,j in zip(a,b)]
        y=[(j-i)/N for i,j in zip(b,c)]
        if min(x+y)<=0 or not stable([med(x),med(y)]):reasons.append(label+':linearity')
        if metric=='user_us' and min(med(x),med(y))*N<250000:reasons.append(label+':short')
        return [(i+j)/2 for i,j in zip(x,y)]
    values={k:pair(k) for k in LABELS}
    if steady:
        for arm in "CR":
            a,b=values[arm],values[arm.lower()]
            if min(a+b)<=0 or not stable([1,med(x/y for x,y in zip(a,b))]):reasons.append(arm+':AA-slope')
            if not all(drift(z,N) for z in (a,b)):reasons.append(arm+':slope-drift')
    ratio=[x/y for x,y in zip(values['R'],values['C']) if y>0 and x>0]
    if len(ratio)!=12 or not drift(ratio,doses[0]):reasons.append('ratio')
    if reasons:return dict(refused=reasons,result=None)
    delta=[x-y for x,y in zip(values['R'],values['C'])]
    return dict(refused=[],result={k:[med(v),*interval(v)] for k,v in
                      dict(C=values['C'],R=values['R'],R_over_C=ratio,R_minus_C=delta).items()})


def refuse(message):
    (out/"rss-no-score.json").write_text(json.dumps({"result":None,"reason":message,"RSS_only":True})+"\n")
    print("RSS_NO_SCORE",message);sys.exit(75)
try:
    ident=json.loads((out/"identity.json").read_text())
    assert ident["product"]=="72aa23da344f6bd08b9663d7e0ab9a41af8a050b"
    assert ident["tree"]=="63eae2d82557fdced51babdcb36d82a52eae8639"
    assert subprocess.check_output(["git","rev-parse","HEAD"]).strip().decode()==ident["product"]
    assert subprocess.check_output(["git","rev-parse","HEAD^{tree}"]).strip().decode()==ident["tree"]
    assert not (data.parent/"native-source").exists()
    frozen=ident["frozen"]
    assert files(data)==frozen["data"] and files(data.parent/"oracle")==frozen["oracle"]
    assert all(files(P(p))==v for p,v in frozen["products"].items())
    assert sha(P.cwd()/"target/release/ryupy")==frozen["cli"]
    assert sha(oracle)==ident["oracle_sha"]=="687fc9c6a666ecb3d29e239d215109fc96f4eb00b54000db31e0aafcdda7fa23"
    assert len(oracle.read_bytes())==1449263 and sha(data/"repo_ids.tsv")=="84e8d23c96521d1bb9b7e6790376eb1167e139251ac49f1b139edd6420d91256"
    pre=json.loads((out/"calibration-pre.json").read_text());post=json.loads((out/"calibration-post.json").read_text())
    assert pre["qualified_measurement_method_only"] and post["qualified_measurement_method_only"]
    floor=max(pre["observed_low_empty_floor_kib"],post["observed_low_empty_floor_kib"])
    minimum=max(32768,8*floor)
    core=int((out/"rss-core.txt").read_text())
    host=[json.loads(x) for x in (out/"rss-host-snapshots.jsonl").read_text().splitlines()]
    assert len(host)==16 and host[0]["tag"]=="initial-a" and host[-1]["tag"]=="final-after-calibration"
    check([r["snapshot"] for r in host],core)
    rows=[{0:{}} for i in range(12)]
    raw=(out/"rss-raw.jsonl").read_text().splitlines()
    assert len(raw)==48
    for txt in raw:
        n,label,j=txt.split("\t",2);n=int(n);r=json.loads(j)
        assert label in LABELS and label not in rows[n][0] and r["record"]=="actual"
        assert r["exit"]==0 and r["group_empty"] and r["core"]==core
        assert max(r["parent_pre_ru_kib"],r["parent_pre_hwm_kib"],r["parent_post_ru_kib"],r["parent_post_hwm_kib"])<=8192
        assert type(r["hwm_kib"]) is int and r["hwm_kib"]>=minimum
        rows[n][0][label]=r
    for n,row in enumerate(rows):assert "".join(row[0])==ORDERS[n%4]
    expected=(out/"rss-output-checks.tsv").read_text().splitlines()
    assert len(expected)==48
    for i,t in enumerate(expected):
        block,label,h,size=t.split("\t")
        assert int(block)==i//4 and label==ORDERS[i//4%4][i%4] and h==ident["oracle_sha"] and int(size)==1449263
    result=gate(rows,1,"hwm_kib",True,False)
    if result["refused"]:refuse(str(result["refused"]))
    value={"scope":"fixed complete GH Archive ranking 280408 events/120976 repos, direct source-free Linux x64 NativeAOT vs CP3.12.13 only",
           "metric":"wait4 max RSS KiB, single direct own payload process, calibrated low native supervisor",
           "calibration_floor_kib":floor,"minimum_actual_kib":minimum,"result":result,"no_CPU_or_wall_or_allocation_claim":True,"product":ident["product"]}
    (out/"rss-qualified.json").write_text(json.dumps(value,sort_keys=True,indent=2)+"\n")
    print("RSS_SCOPED_QUALIFIED",json.dumps(value,sort_keys=True))
except (OSError,ValueError,AssertionError,IndexError,KeyError,TypeError,AttributeError) as e:refuse(repr(e))

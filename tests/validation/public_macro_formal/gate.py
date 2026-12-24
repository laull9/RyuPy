import random,statistics
med=statistics.median
LABELS='CRcr'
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


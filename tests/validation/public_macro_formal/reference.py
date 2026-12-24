"""Independent CP-only reference, not shipped or executed by RyuPy."""
from collections import Counter,defaultdict
from pathlib import Path
import json,sys
dataset=sys.argv[1]
groups=int(sys.argv[2])
lock=json.loads(Path("dataset-lock.json").read_text())
def traffic(hour):
    d=Counter();m=Counter()
    for line in Path(f"traffic-{hour}.tsv").read_text().splitlines():
        page,device,count=map(int,line.split("\t"))
        (d if device==0 else m)[page]+=count
    keys=d.keys()|m.keys()
    expected=lock["groups"][hour]
    assert len(keys)==expected["distinct_pages"] and sum(d.values())==expected["counts"]["device0_views"] and sum(m.values())==expected["counts"]["device1_views"]
    print("traffic",hour,len(keys),sum(d.values()),sum(m.values()))
    rank=sorted(keys,key=lambda x:(-(d[x]+m[x]),x))[:100]
    for p in rank:print(p,d[p]+m[p],d[p],m[p])
def weather(period):
    lo={};hi={}
    for line in Path(f"weather-{period}.tsv").read_text().splitlines():
        s,day,element,val=map(int,line.split("\t"));(lo if element==0 else hi)[(s,day)]=val
    complete=lo.keys()&hi.keys();all_days=lo.keys()|hi.keys()
    assert len(complete)==lock["groups"][period]["complete_station_days"]
    crossed=sum(lo[k]>hi[k] for k in complete)
    by=defaultdict(list)
    for s,day in complete:
        if lo[s,day]<=hi[s,day]:by[s].append((lo[s,day],hi[s,day]))
    print("weather",period,len(all_days),len(complete),len(all_days-complete),crossed,len(by))
    for s,rows in sorted(by.items()):
        print(s,len(rows),min(x for x,y in rows),max(y for x,y in rows),sum(x for x,y in rows),sum(y for x,y in rows),max(y-x for x,y in rows))
for index in range(groups):(traffic if dataset=="traffic" else weather)(index)

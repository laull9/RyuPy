"""Only original exact outputs; raw observations, never substitute for missing formal timing dose."""
import hashlib,json,os,pathlib,statistics,sys
from screen import check
from gate import gate
P=pathlib.Path;W=P(os.environ["WORKROOT"]);OUT=W/"receipts";name=sys.argv[1];F=OUT/name;case=W/"case"
def load(p):return json.loads(p.read_text())
def H(b):return hashlib.sha256(b).hexdigest()
def save(p,o):p.write_text(json.dumps(o,sort_keys=True,indent=2,ensure_ascii=False)+"\n")
def distribution(x):return {"median":statistics.median(x),"min":min(x),"max":max(x),"n":len(x)} if x else None
def readlines(p):return [json.loads(x) for x in p.read_text().splitlines()] if p.is_file() else []
if name=="final":
    allrows={x.parent.name:load(x) for x in sorted(OUT.glob("*/summary.json"))}
    cal={}
    for side in ("pre","post"):
        f=OUT/("calibration-"+side+".json")
        cal[side]=load(f) if f.is_file() else {}
    valid=all(x.get("qualified_measurement_method_only") for x in cal.values())
    floor=max((x.get("observed_low_empty_floor_kib",0) for x in cal.values()),default=0)
    minimum=max(32768,8*floor)
    for x in allrows.values():
        if not valid or (OUT/"global_host_hold").exists() or not x.get("exact_72") or not x.get("quiet_local") or not x.get("host_global_eligible",False):
            x["rss_qualified"]=False;x["rss_reason"]="calibration/host/exact-72 gate held"
        elif min((y["hwm_kib"] for row in x["rows"] for y in row.values()),default=0)<minimum:
            x["rss_qualified"]=False;x["rss_reason"]="payload HWM below max(32768 KiB, 8x floor)"
        else:
            reasons=[]
            for a,b in (("C","M"),("C","R"),("M","R")):
                rows=[{0:{("C" if k==a else "c" if k==a.lower() else "R" if k==b else "r"):v
                            for k,v in row.items() if k.upper() in (a,b)}} for row in x["rows"]]
                val=gate(rows,1,"hwm_kib",True,False)
                if val["refused"]:reasons.extend([a+b+":"+y for y in val["refused"]])
            x["rss_qualified"]=not reasons
            x["rss_reason"]=reasons
        x.pop("rows",None)
        print("BENCH_REFRESH_RAW_FINAL",json.dumps(x,ensure_ascii=False,sort_keys=True),flush=True)
    save(OUT/"all-raw-metrics.json",{"case_rows":allrows,"calibration_qualified":valid,"floor_kib":floor,"minimum_qualified_rss_kib":minimum,
         "scope":"original full fixed process only; CPU/wall unscored (no original 0/N/2N/3N dose), no ratios; JIT/AOT separate"})
    sys.exit(0)
if not (F/"plan.json").exists():
    save(F/"summary.json",{"name":name,"status":"prepare-failed","timing_qualified":False,"rss_qualified":False})
    sys.exit(0)
plan=load(F/"plan.json");result={"name":name,"category":plan["category"],"status":plan["status"],"timing_qualified":False,"rss_qualified":False,
    "timing_reason":"no original natural 0/N/2N/3N dose; old precision/linearity not inferred","raw":{},"exact_72":False,"rows":[]}
for label,arm in plan["arms"].items():
    ns=[s["alloc_bytes"] for s in arm.get("instrumented_stats",[]) if isinstance(s.get("alloc_bytes"),int)]
    result["raw"][label]={"arm_status":arm["status"],"build_ms_unqualified":arm.get("build_ms"),"alloc_bytes":distribution(ns),"dist_bytes":arm.get("dist_bytes")}
if plan["status"]=="semantic-ok":
    oracle=(F/"oracle.stdout").read_bytes();err=(F/"oracle.stderr").read_bytes()
    log=F/"raw.tsv";rows={k:{} for k in range(12)};all_ok=True;core=int((OUT/"core.txt").read_text())
    sequence=[]
    if log.is_file():
        for line in log.read_text().splitlines():
            block,label,code,text=line.split("\t",3);block=int(block);code=int(code)
            base=case/("sample-"+str(block)+"-"+label)
            stdout=base.with_suffix(".stdout");stderr=base.with_suffix(".stderr")
            try:
                r=json.loads(text);assert r["exit"]==0 and code==0 and r["core"]==core and r["group_empty"]
                assert max(r["parent_pre_ru_kib"],r["parent_pre_hwm_kib"],r["parent_post_ru_kib"],r["parent_post_hwm_kib"])<=8192
                assert stdout.read_bytes()==oracle and stderr.read_bytes()==err
                r["stdout_sha"]=H(oracle);r["stderr_sha"]=H(err);r["cpu_us"]=r["user_us"]+r["sys_us"]
                if block>=0:
                    assert label not in rows[block];rows[block][label]=r;sequence.append((block,label))
            except Exception:
                all_ok=False
                if stdout.is_file(): (F/("failed-"+base.name+".stdout")).write_bytes(stdout.read_bytes())
                if stderr.is_file(): (F/("failed-"+base.name+".stderr")).write_bytes(stderr.read_bytes())
    expect=[(int(a[0]),a[1]) for a in [s.split("\t") for s in (case/"schedule.tsv").read_text().splitlines()] if int(a[0])>=0]
    result["exact_72"]=all_ok and sequence==expect and len(sequence)==72
    result["rows"]=list(rows.values())
    result["raw"]["C"]={"arm_status":"oracle"}
    for label in "CMR":
        r=[v for row in rows.values() for k,v in row.items() if k.upper()==label]
        result["raw"][label].update({key:distribution([x[key] for x in r]) for key in ("wall_us","user_us","sys_us","hwm_kib")})
    s=readlines(F/"host.jsonl")
    try:
        assert len(s)==15 and all("error" not in x for x in s)
        check([x["snapshot"] for x in s],core)
        assert all(x["memory"]==s[0]["memory"] for x in s)
        result["quiet_local"]=True
    except Exception as e:result["quiet_local"]=False;result["local_host_hold"]=repr(e)
    result["host_global_eligible"]=(OUT/"global_host_hold").exists() is False
    # Actual per-pair A/A and order/half drift. Retain rejection reasons, no timing score.
    if result["exact_72"]:
        result["timing_direct_checks"]={}
        for a,b in (("C","M"),("C","R"),("M","R")):
            sub=[{0:{("C" if k==a else "c" if k==a.lower() else "R" if k==b else "r"):v
                      for k,v in row.items() if k.upper() in (a,b)}} for row in rows.values()]
            result["timing_direct_checks"][a+b]={k:gate(sub,1,k,result["quiet_local"],False)["refused"] for k in ("wall_us","user_us","cpu_us")}
save(F/"summary.json",result)
print("BENCH_RAW_INTERMEDIATE",json.dumps({k:v for k,v in result.items() if k!="rows"},sort_keys=True,ensure_ascii=False),flush=True)

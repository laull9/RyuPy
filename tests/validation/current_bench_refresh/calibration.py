"""Preregistered native supervisor RSS-only calibration, not an app score."""
import json,sys,statistics,pathlib
P=pathlib.Path
raw=P(sys.argv[1]);rows=[json.loads(l) for l in raw.read_text().splitlines()]
assert len(rows)==2*(4*3+2*3)
pairs=[]
for child,parent in zip(rows[::2],rows[1::2]):
    assert child["record"]=="child" and parent["record"]=="parent"
    assert child["pid"]==parent["child_pid"] and child["mib"]==parent["child_mib"] and parent["exit"]==0
    assert child["touched_bytes"]==child["mib"]*1024*1024 and child["page_size"] in (4096,8192,16384,65536)
    pairs.append((child,parent))
low={m:[(c,p) for c,p in pairs if p["parent_mib"]==0 and c["mib"]==m] for m in (0,16,64,128)}
high={m:[(c,p) for c,p in pairs if p["parent_mib"]==96 and c["mib"]==m] for m in (0,16)}
assert all(len(x)==3 for x in (*low.values(),*high.values()))
reasons=[]
def require(ok,reason):
    if not ok:reasons.append(reason)
def med(values):return statistics.median(values)
def tolerance(expected):return max(2048,expected*0.02)
def within(value,expected):return abs(value-expected)<=tolerance(expected)
base_wait=med([p["child_wait4_kib"] for c,p in low[0]])
base_self=med([c["post_ru_kib"] for c,p in low[0]])
base_hwm=med([c["post_hwm_kib"] for c,p in low[0]])
base_rss=med([c["post_rss_kib"] for c,p in low[0]])
for m,items in low.items():
    for c,p in items:
        require(max(p["parent_pre_ru_kib"],p["parent_peak_kib"],p["parent_hwm_kib"],c["pre_ru_kib"],c["pre_hwm_kib"])<=8192,f"low supervisor/child exec floor >8 MiB at {m}")
        require(abs(p["child_wait4_kib"]-c["post_ru_kib"])<=2048,f"wait4 vs own ru_maxrss mismatch at {m}")
        require(abs(p["child_wait4_kib"]-c["post_hwm_kib"])<=2048,f"wait4 vs actual process VmHWM mismatch at {m}")
        require(within(p["child_wait4_kib"]-base_wait,m*1024),f"wait4 touch response error at {m}")
        require(within(c["post_ru_kib"]-base_self,m*1024),f"child own touch response error at {m}")
        require(within(c["post_hwm_kib"]-base_hwm,m*1024),f"VmHWM touch response error at {m}")
        require(within(c["post_rss_kib"]-base_rss,m*1024),f"VmRSS touch response error at {m}")
    seq=[p["child_wait4_kib"] for c,p in items]
    require(max(seq)-min(seq)<=2048,f"per-dose wait4 spread >2 MiB at {m}")
require(base_wait<=8192 and max(p["child_wait4_kib"] for c,p in low[0])<=8192,"empty child measured HWM floor >8 MiB")
for a,b in ((16,64),(64,128)):
    x=med([p["child_wait4_kib"] for c,p in low[a]]);y=med([p["child_wait4_kib"] for c,p in low[b]])
    require(within(y-x,(b-a)*1024),f"adjacent known touch slope error {a}->{b}")
negative=[]
for m,items in high.items():
    for c,p in items:
        require(p["parent_peak_kib"]>=90*1024 and p["parent_hwm_kib"]>=90*1024,"large parent control failed to actually touch")
        require(p["parent_peak_kib"]>8192,"large parent must be excluded by floor gate")
        negative.append({"parent_peak_kib":p["parent_peak_kib"],"child_mib":m,"child_wait4_kib":p["child_wait4_kib"],"child_actual_hwm_kib":c["post_hwm_kib"],
                         "parent_floor_visible":p["child_wait4_kib"]-c["post_hwm_kib"]>=64*1024})
receipt={"method":"native own-process posix_spawn/wait4 and child actual post-touch VmHWM, no timing",
         "thresholds":{"low_floor_max_kib":8192,"touch_delta_tolerance":"max(2048 KiB, 2% expected)","per_dose_spread_max_kib":2048,"wait4_vs_child_max_kib":2048},
         "observed_low_empty_floor_kib":base_wait,
         "low_medians_wait4_kib":{str(m):med([p["child_wait4_kib"] for c,p in items]) for m,items in low.items()},
         "low_medians_child_vmHwm_kib":{str(m):med([c["post_hwm_kib"] for c,p in items]) for m,items in low.items()},
         "high_parent_negative":negative,"qualified_measurement_method_only":not reasons,"reasons":reasons,"application_rss_scored":False,"host_timing_qualified":False}
P(sys.argv[2]).write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
print(("NATIVE_RSS_METHOD_QUALIFIED_ONLY" if not reasons else "NATIVE_RSS_METHOD_REFUSED"),json.dumps(receipt,sort_keys=True))
if reasons:sys.exit(75)

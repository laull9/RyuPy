"""Independent public parse 1.20.2 caller. No replacement parser or package changes."""
import sys
import parse as parsing

def show(tag,r):
    if r is None:
        print(tag,"None")
        return
    print(tag,repr(r.fixed),repr(r.named),repr(r.spans))

def numeric():
    r=parsing.parse("sensor={:d} load={:f} ratio={:%} count={:n} mask={:x}",
                    "sensor=42 load=1.25 ratio=12.5% count=1,234 mask=0xFF")
    assert r is not None and r.fixed==(42,1.25,0.125,1234,255)
    show("numeric",r)
    r=parsing.parse("{:b} {:o} {:x} {:e} {:F}","0b101 0o17 0x2A 1.25e2 10.500")
    assert r is not None and r.fixed[:4]==(5,15,42,125.0) and str(r.fixed[4])=="10.500"
    show("bases-decimal",r)
    print("decimal-type",type(r.fixed[4]).__name__)
    r=parsing.parse("{:2d}{:2d}","0440")
    assert r.fixed==(4,40)
    show("width",r)

def named():
    r=parsing.parse("ID={user-id:d}; meta={meta.kind:w}; value={data[value]:d}",
                    "ID=17; meta=ok; value=2048")
    assert r.named=={"user-id":17,"meta.kind":"ok","data":{"value":2048}}
    show("nested-dotted-hyphen",r)
    print("lookup",r["user-id"],r["meta.kind"],r["data"]["value"],"user-id" in r)
    r=parsing.parse("item={name:w}; again={name:w}","item=alpha; again=alpha")
    assert r.named=={"name":"alpha"}
    show("repeated",r)
    assert parsing.parse("item={name:w}; again={name:w}","item=alpha; again=beta") is None
    print("repeat-mismatch",True)

def searching():
    p=parsing.compile("id={id:d}")
    text="h id=12 x id=34 y id=56"
    r=p.search(text,2,10)
    assert r.named=={"id":12}
    show("search-limited",r)
    values=[]
    for r in p.findall(text):
        values.append(r["id"])
        show("findall",r)
    assert values==[12,34,56]
    print("values",repr(values))
    r=p.parse("id=77")
    assert r["id"]==77
    show("reuse-first",r)
    r=p.parse("id=88")
    assert r["id"]==88
    show("reuse-second",r)
    assert p.parse("x id=99") is None
    print("anchored",True)

events=[]
@parsing.with_pattern(r"\d+")
def convert(text):
    events.append(text)
    return int(text)*10

def deferred():
    p=parsing.compile("value={v:Scaled}",{"Scaled":convert})
    pending=p.parse("value=12",evaluate_result=False)
    assert pending is not None and not events
    print("pending",type(pending).__name__,pending.match.group(0),repr(events))
    r=pending.evaluate_result()
    assert r["v"]==120 and events==["12"]
    show("evaluated",r)
    print("callback",repr(events))
    r=p.search("xx value=34 yy")
    assert r["v"]==340 and events==["12","34"]
    show("custom-search",r)
    print("callback2",repr(events))
    assert p.parse("value=no") is None and events==["12","34"]
    print("custom-negative",True)

def dates():
    r=parsing.parse("date={:%Y-%m-%d %H:%M:%S}","date=2020-02-29 12:34:56")
    d=r.fixed[0]
    assert (d.year,d.month,d.day,d.hour,d.minute,d.second)==(2020,2,29,12,34,56)
    print("datetime",type(d).__name__,d.isoformat(),repr(r.spans))
    r=parsing.parse("day={:%Y/%m/%d}","day=2024/02/29")
    d=r.fixed[0]
    assert (d.year,d.month,d.day)==(2024,2,29)
    print("date",type(d).__name__,d.isoformat(),repr(r.spans))
    r=parsing.parse("clock={:%H:%M}","clock=10:26")
    d=r.fixed[0]
    assert (d.hour,d.minute)==(10,26)
    print("time",type(d).__name__,d.isoformat(),repr(r.spans))

def timezone_date():
    r=parsing.parse("{:ti}","2020-02-29T12:34:56+05:30")
    d=r.fixed[0]
    assert (d.year,d.month,d.day,d.hour,d.minute,d.second)==(2020,2,29,12,34,56)
    assert d.utcoffset().total_seconds()==19800
    print("offset",type(d).__name__,d.isoformat(),d.utcoffset().total_seconds(),d.tzname(),repr(r.spans))

def controls():
    print("version",parsing.__version__)
    assert parsing.__version__=="1.20.2"
    r=parsing.parse("SPAM","spam")
    assert r is not None
    show("case-insensitive",r)
    assert parsing.parse("SPAM","spam",case_sensitive=True) is None
    print("case-sensitive",True)
    r=parsing.parse("{{{name:w}}}","{alpha}")
    assert r["name"]=="alpha"
    show("escaped-braces",r)
    assert parsing.parse("count={:d}","count=none") is None
    print("bad-number",True)
    try:
        parsing.compile("{name:d} {name:w}")
    except Exception as e:
        print("conflicting-field",type(e).__name__,str(e))
        assert type(e).__name__=="RepeatedNameError"
    else:
        raise AssertionError("expected duplicated-name type conflict")
case=sys.argv[1]
if case=="numeric":
    numeric()
elif case=="named":
    named()
elif case=="search":
    searching()
elif case=="deferred":
    deferred()
elif case=="dates":
    dates()
elif case=="timezone":
    timezone_date()
elif case=="controls":
    controls()
else:
    raise ValueError("unknown case")
print("finished parse-"+case)

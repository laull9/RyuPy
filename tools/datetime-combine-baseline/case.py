if CASE == "values":
    import datetime as m
    from datetime import date, time, datetime, timezone, timedelta
    f=datetime.combine
    d=date(2024,2,29)
    t=time(23,59,58,987654,fold=1)
    print("identity",datetime is m.datetime)
    for v in (f(d,t),f(date=d,time=t),f(time=t,date=d),f(datetime(2024,2,29,4,5,6,7,tzinfo=timezone.utc),t)):
        print("value",type(v) is datetime,v.isoformat(),v.date()==d,v.time()==t,v.fold,v.tzinfo is None)
    zone=timezone(timedelta(hours=5,minutes=45))
    t=time(1,2,3,456789,zone,fold=1)
    for v in (f(d,t),f(d,t,None),f(d,t,timezone.utc),f(time=t,date=d,tzinfo=zone)):
        print("zone",v.isoformat(),v.fold,v.tzinfo is zone,v.tzinfo is timezone.utc,v.tzinfo is None)
    print("edge",f(date.min,time.min).isoformat(),f(date.max,time.max).isoformat())
    start=date(2024,2,28)
    times=[time(9,0),time(16,30,0,1)]
    for i in range(3):
        day=start+timedelta(days=i)
        for tick in times:
            event=f(day,tick)
            print("schedule",event.isoformat(),event.date()==day,event.time()==tick)
elif CASE == "callbacks":
    from datetime import datetime, date, time, timezone, timedelta, tzinfo
    class Zone(tzinfo):
        def __init__(self):
            self.calls=[]
            self.expected=None
        def utcoffset(self,dt):
            self.calls.append(("offset",dt is self.expected,dt is None))
            return timedelta(hours=2)
        def dst(self,dt):
            self.calls.append(("dst",dt is self.expected,dt is None))
            return timedelta(0)
        def tzname(self,dt):
            self.calls.append(("name",dt is self.expected,dt is None))
            return "Z"
    z=Zone()
    t=time(2,3,4,5,z,fold=1)
    x=datetime.combine(date(2024,10,27),t)
    print("construct",x.tzinfo is z,x.fold,z.calls)
    z.expected=x
    print("callback",x.utcoffset().total_seconds(),x.dst().total_seconds(),x.tzname(),z.calls)
    before=len(z.calls)
    y=datetime.combine(x,t,None)
    w=datetime.combine(date(2024,10,27),time(1,2),z)
    print("override",y.tzinfo is None,w.tzinfo is z,y.fold,w.fold,len(z.calls)==before)
    z.expected=w
    print("late",w.utcoffset().total_seconds(),z.calls[-1])
elif CASE == "errors":
    from datetime import datetime, date, time, timezone
    class Fake:
        def __init__(self):
            self.year=2024
            self.month=2
            self.day=29
            self.hour=1
            self.minute=2
            self.second=3
            self.microsecond=4
            self.fold=1
            self.tzinfo=timezone.utc
    f=datetime.combine
    d=date(2024,2,29)
    t=time(1)
    for label,fn in (
        ("bad-date",lambda:f("2024-02-29",t)),
        ("bad-time",lambda:f(d,datetime(2024,2,29))),
        ("bad-zone",lambda:f(d,t,7)),
        ("fake-date",lambda:f(Fake(),t)),
        ("fake-time",lambda:f(d,Fake())),
        ("fake-zone",lambda:f(d,t,Fake())),
        ("missing",lambda:f(d)),
        ("unknown",lambda:f(d,t,unknown=1)),
        ("duplicate",lambda:f(d,t,date=d)),
        ("too-many",lambda:f(d,t,None,None))):
        try:
            fn()
            print(label,"unexpected-success")
        except TypeError as e:
            print(label,type(e).__name__,str(e))
elif CASE == "metadata":
    from datetime import datetime
    f=datetime.combine
    print("metadata",type(f).__name__,f.__name__,f.__qualname__,f.__self__ is datetime)
    try:
        print("module",f.__module__)
    except AttributeError as e:
        print("module-attribute",str(e))
    print("saved-equals",f==datetime.combine)
elif CASE == "old_guards":
    from datetime import date,time,datetime,timedelta,timezone,tzinfo
    z=timezone(timedelta(hours=5,minutes=45))
    d=date.fromordinal(738945)
    x=datetime(2024,2,29,1,2,3,4,z,fold=1)
    t=x.time()
    tt=x.timetz()
    print("old",type(d) is date,type(x) is datetime,type(t) is time,type(tt) is time)
    print("fields",d.isoformat(),x.toordinal(),x.date().isoformat(),t.isoformat(),tt.isoformat(),t.fold,tt.fold,tt.tzinfo is z)
    print("replace",x.replace(tzinfo=None).isoformat(),x.replace(fold=0).fold,(x+timedelta(days=1)).isoformat())
    print("delta",(datetime.fromordinal(x.toordinal())-datetime(2024,2,28)).total_seconds())
    class Zone(tzinfo):
        def __init__(self):
            self.calls=[]
            self.expected=None
        def utcoffset(self,dt):
            self.calls.append(dt is self.expected)
            return timedelta(hours=2)
    zone=Zone()
    old=datetime(2024,2,29,6,7,8,9,zone,fold=1)
    print("old-construct",old.tzinfo is zone,old.fold,zone.calls)
    zone.expected=old
    print("old-callback",old.utcoffset().total_seconds(),zone.calls)
elif CASE == "old_subclasses":
    from datetime import date, time, datetime
    class D(date):
        pass
    class T(time):
        pass
    class DT(datetime):
        pass
    d=D(2024,2,29)
    t=T(1,2,3,4,fold=1)
    out=DT.combine(d,t)
    print("old-subclass-boundary",type(out) is DT,out.isoformat(),out.fold)

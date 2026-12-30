if CASE == "fixed_clock":
    from datetime import datetime,timezone,timedelta
    import time
    print("clock",time.time())
    for label,z in (("utc",timezone.utc),("named",timezone(timedelta(hours=5,minutes=45),"N")),("positive-fraction",timezone(timedelta(hours=3,seconds=7,microseconds=123456))),("negative-fraction",timezone(-timedelta(hours=9,seconds=5,microseconds=654321))),("wide",timezone(timedelta(hours=20)))):
        try:
            d=datetime.now(z)
            q=d.utcoffset()
            offset=(q.days*86400+q.seconds)*1000000+q.microseconds
            print("now",label,d.year,d.month,d.day,d.hour,d.minute,d.second,d.microsecond,d.fold,d.tzinfo is z,type(d) is datetime,offset,d.replace(microsecond=0).microsecond)
        except Exception as e:
            print("missing",label,type(e).__name__,str(e))
    print("clock",time.time())
elif CASE == "held_now":
    from datetime import datetime,timezone,timedelta,tzinfo
    class Zone(tzinfo):
        def __init__(self):
            self.events=[]
        def fromutc(self,dt):
            self.events.append(("fromutc",dt.tzinfo is self))
            return dt
    z=Zone()
    try:
        d=datetime.now(z)
        print("custom",d.tzinfo is z,z.events)
    except Exception as e:
        print("custom-error",type(e).__name__,str(e),z.events)
    print("member",hasattr(datetime,"now"))
    for label,call in (("integer",lambda:datetime.now(1)),("unknown",lambda:datetime.now(unknown=timezone.utc)),("duplicate",lambda:datetime.now(timezone.utc,tz=timezone.utc)),("too-many",lambda:datetime.now(timezone.utc,None))):
        try:
            call()
            print(label,"unexpected success")
        except Exception as e:
            print(label,type(e).__name__,str(e))
    try:
        f=datetime.now
        print("metadata",type(f).__name__,f.__name__,f.__qualname__,f.__self__ is datetime)
    except Exception as e:
        print("metadata",type(e).__name__,str(e))
elif CASE == "old_local_held":
    from datetime import datetime,timezone,timedelta
    d=datetime(2024,1,1,12,30,5,6,fold=1)
    for label,call in (("naive-timestamp",lambda:d.timestamp()),("naive-zone",lambda:d.astimezone(timezone.utc)),("omitted-zone",lambda:d.replace(tzinfo=timezone.utc).astimezone())):
        try:
            call()
            print(label,"accepted")
        except Exception as e:
            print(label,type(e).__name__,str(e))
    print("fixed",d.replace(tzinfo=timezone.utc).isoformat(),d.fold,d.replace(fold=0).fold)

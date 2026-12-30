# CP-only local timezone observation; never copied to or run by native.
import datetime,time,os
print("TZ",os.environ.get("TZ"),time.tzname,time.daylight,time.timezone,getattr(time,"altzone",None))
for label,d in (("omitted",datetime.datetime.now()),("none",datetime.datetime.now(None))):
    print("local",label,d.year,d.month,d.day,d.hour,d.minute,d.second,d.microsecond,d.fold,d.tzinfo is None,type(d) is datetime.datetime)
for t in (1730611800,1730615400):
    d=datetime.datetime.fromtimestamp(t)
    print("known",t,d.isoformat(),d.fold)

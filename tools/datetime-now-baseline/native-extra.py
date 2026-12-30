# Native-only held omission/None/fake/custom boundary; no local timezone behavior.
from datetime import datetime,timezone,timedelta,tzinfo
class Fake:
    def __init__(self):
        self.events=[]
    def fromutc(self,d):
        self.events.append("fromutc")
        return d
    def utcoffset(self,d):
        self.events.append("offset")
        return timedelta(0)
class Custom(tzinfo):
    def __init__(self):
        self.events=[]
    def fromutc(self,d):
        self.events.append("fromutc")
        return d
    def utcoffset(self,d):
        self.events.append("offset")
        return timedelta(0)
fake=Fake()
custom=Custom()
for label,call in (("omitted",lambda:datetime.now()),("none",lambda:datetime.now(None)),("none-keyword",lambda:datetime.now(tz=None)),("fake",lambda:datetime.now(fake)),("custom",lambda:datetime.now(custom))):
    try:
        call()
        print(label,"unexpected-success")
    except Exception as e:
        print(label,type(e).__name__,str(e))
print("events",fake.events,custom.events)
d=datetime.now(tz=timezone.utc)
q=d.utcoffset()
offset=(q.days*86400+q.seconds)*1000000+q.microseconds
print("now", "utc-keyword", d.year,d.month,d.day,d.hour,d.minute,d.second,d.microsecond,d.fold,d.tzinfo is timezone.utc,type(d) is datetime,offset,d.replace(microsecond=0).microsecond)

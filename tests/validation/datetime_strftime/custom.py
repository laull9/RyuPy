from datetime import datetime, timedelta, tzinfo
events = []
class Zone(tzinfo):
    def utcoffset(self, dt):
        events.append('offset')
        return timedelta(hours=2)
    def dst(self, dt):
        events.append('dst')
        return timedelta(0)
    def tzname(self, dt):
        events.append('name')
        return '%Y-name'
v = datetime(2024, 2, 29, tzinfo=Zone())
for fmt in ['%Y', '%z', '%Z', '%z|%Z|%z|%Z']:
    events.clear()
    print('custom', repr(fmt), repr(v.strftime(fmt)), events)

"""CP-only extension contracts outside ordinary native JSONDecoder scope."""
import json
events=[]
class Index:
    def __index__(self):
        events.append("index")
        return 2
class Text(str):
    pass
class Decoder(json.JSONDecoder):
    def decode(self,s):
        events.append("decode-override")
        return super().decode(s)
d=json.JSONDecoder()
print("custom-index",repr(d.raw_decode(" 42",Index())),repr(events))
print("str-subclass",repr(d.raw_decode(Text("[1] tail"))))
print("custom-cls",repr(json.loads("42",cls=Decoder)),repr(events))
print("scanner-internals",type(d.scan_once).__name__,repr(d.scan_once("42 tail",0)))
f=d.raw_decode
print("saved-bound",f.__self__ is d,f.__func__ is json.JSONDecoder.raw_decode)
print("class-descriptor",repr(json.JSONDecoder.raw_decode(d,"1 tail")))
print("finished held")

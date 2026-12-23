class Record:
    level=100
    def identity(self):
        return self
def call(obj):
    return obj.identity()
def read(obj):
    return obj.level
first=Record()
second=Record()
first.a=1
first.b=2
second.b=3
second.a=4
try:
    a=first.__dict__
    b=second.__dict__
    print("dicts",a is first.__dict__,a is not b,list(a),list(b))
    print("cached",read(first),call(first) is first)
    a["level"]=5
    a["identity"]=lambda: "changed"
    print("live",read(first),call(first))
    del a["level"]
    del a["identity"]
    print("fallback",read(first),call(first) is first)
    first.a=6
    print("attribute",a["a"])
    del first.b
    print("deleted",list(a))
    fresh={"z":8}
    first.__dict__=fresh
    print("rebound",first.__dict__ is fresh,a is not fresh,first.z,second.a)
    del first.__dict__
    print("cleared",first.__dict__ is not fresh, len(first.__dict__),fresh["z"])
except AttributeError as e:
    print("instance-dict-unavailable",type(e).__name__)

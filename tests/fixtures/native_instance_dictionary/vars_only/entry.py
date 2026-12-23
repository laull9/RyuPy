class Record:
    pass
obj=Record()
obj.alpha=5
d=vars(obj)
call=vars
print("vars", d is call(obj),d)
d["beta"]=7
print("live",obj.beta)
obj.alpha=11
print("back",d["alpha"])
try:
    vars(1)
except TypeError as e:
    print("no-dict",str(e))
try:
    vars(obj,obj)
except TypeError as e:
    print("arity",str(e))
try:
    vars(object=obj)
except TypeError as e:
    print("keywords",str(e))

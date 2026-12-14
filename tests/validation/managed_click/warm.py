import io
import codecs
from codecs import lookup
info=lookup("utf-8")
real=codecs.lookup
calls=[]
def other(name):
    calls.append(name)
    return info
codecs.lookup=other
print(codecs.lookup("other") is info,lookup("utf-8") is info,real is lookup,calls)
codecs.lookup=real
print(lookup.__module__,lookup.__name__,lookup("UTF 8") is info,info.name)
for name in ["ascii","cp1252","latin-1","utf-8-sig","unknown-codec"]:
    try:print(name,lookup(name).name)
    except NotImplementedError:print(name,"unsupported")
    except LookupError:print(name,"missing")
print(lookup("utf-8") is info)

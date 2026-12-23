import gettext
N=gettext.NullTranslations
a=N()
a.add_fallback(a)
try:
    print("lookup",a.gettext("hello"))
except (NotImplementedError,RecursionError) as error:
    print("lookup",type(error).__name__)
try:
    a.add_fallback(a)
    print("append succeeded")
except (NotImplementedError,RecursionError) as error:
    print("append",type(error).__name__)
a.__init__()
print("recovered",a.gettext("hello"))
current=a
for i in range(140):
    other=N()
    current.add_fallback(other)
    current=other
try:
    print("long",a.gettext("hello"))
except (NotImplementedError,RecursionError) as error:
    print("long",type(error).__name__)

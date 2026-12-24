from io import BytesIO
a=BytesIO(b'abc')
b=BytesIO(b'z')
close=a.close
n=-1.25
ratio=n.as_integer_ratio
other=(7).conjugate
print("before",close.__self__ is a,ratio.__self__ is n,close.__name__,ratio.__name__,type(close) is type(ratio),a.read(1),b.read(1))
def tick():
    print("arg")
    return 1
try:
    close(tick())
except TypeError:
    print("badclose",a.closed)
try:
    ratio(tick())
except TypeError:
    print("badratio",ratio())
print("close",close(),a.closed,b.closed)
print("saved",ratio(),other(),close.__self__ is a,ratio.__self__ is n)
try:
    a.read()
except ValueError:
    print("closedread")
print("repeat",close(),a.closed,b.read())
b.close()
print("final",b.closed,ratio())

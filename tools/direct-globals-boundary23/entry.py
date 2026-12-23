import subject

d = subject.namespace()
print(d is subject.namespace(), d["counter"], subject.current())
d["counter"] = 9
print(subject.current(), subject.counter)
subject.write(11)
print(subject.current(), d["counter"])
del d["counter"]
try:
    subject.current()
except NameError:
    print("unbound")
subject.write(13)
print(d["counter"], subject.current())

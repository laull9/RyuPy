import subject
def replacement(value):
    return "legal generic setter string"
setter=setattr
def write(module,name,value):
    setter(module,name,value)
saved=subject.stable
print("initial",subject.direct(5))
write(subject,"stable",saved)
print("same reference",subject.direct(5))
write(subject,"stable",replacement)
assert subject.stable is replacement
print("actual and internal",subject.stable(5),subject.direct(5),saved(5))
write(subject,"solo",replacement)
print("no direct dependency",subject.solo(5),subject.direct_untouched(5))
write(subject,"stable",saved)
print("restore",subject.direct(5))

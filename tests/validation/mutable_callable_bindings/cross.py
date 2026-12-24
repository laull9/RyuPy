import subject
from subject import stable as frozen
def replacement(value):
    return "legal cross-module string"
original=subject.stable
assert original is frozen
print("initial",subject.direct(5),subject.direct_untouched(5),subject.solo(5))
subject.stable=subject.stable
print("same reference",subject.direct(5))
subject.stable=replacement
assert subject.stable is replacement
print("actual and internal",subject.stable(5),subject.direct(5),frozen(5))
subject.solo=replacement
print("no direct dependency",subject.solo(5),subject.direct_untouched(5))
subject.stable=original
print("restore",subject.direct(5),subject.direct_untouched(5))

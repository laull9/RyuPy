import subject
from subject import stable as saved
old = subject.stable
old_dynamic = subject.dynamic
replace = subject.replacement
subject.stable = old
subject.dynamic = old_dynamic
print("same", subject.stable is old, subject.dynamic is old_dynamic)
try:
    subject.stable = replace
except NotImplementedError:
    print("stable refused")
else:
    print("stable accepted")
apply = setattr
try:
    apply(subject, "dynamic", replace)
except NotImplementedError:
    print("dynamic refused")
else:
    print("dynamic accepted")
print(subject.stable is old, subject.dynamic is old_dynamic, subject.inside(5), subject.inside_dynamic(5), saved(5))
subject.solo = replace
subject.ordinary_unknown = (3, 4)
print(subject.solo(5), subject.ordinary_unknown)

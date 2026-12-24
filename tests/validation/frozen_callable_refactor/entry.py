import subject
from subject import stable as frozen
print(subject.inside(5), subject.inside_same(5), subject.inside_dynamic(5), subject.solo(5))
assert subject.stable is frozen

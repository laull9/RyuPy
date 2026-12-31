# Adjacent fallback semantics; singleton key omission is an existing native boundary.
events = []

def key(row):
    events.append(row[1])
    return row[0]

for mode in ("late", "random"):
    data = []
    state = 17
    for i in range(257):
        state = (state * 7919 + 13) % 1009
        key_value = 100000 + (i // 2 if mode == "late" else state)
        data.append((key_value, i))
    if mode == "late":
        data[-1] = (99999, 256)
    for reverse in (False, True):
        events.clear()
        output = sorted(data, key=key, reverse=reverse)
        assert events == list(range(len(data)))
        assert output is not data
        for i in range(len(output)):
            assert output[i] is data[output[i][1]]
            if i:
                if reverse:
                    assert output[i-1][0] >= output[i][0]
                else:
                    assert output[i-1][0] <= output[i][0]
                if output[i-1][0] == output[i][0]:
                    assert output[i-1][1] < output[i][1]
        print("fallback", mode, reverse, output[:2], output[-2:], sum(r[0] for r in output))

# Key callback mutates the original input at the same count and invokes an independent sort.
source = [(100000, 0), (100001, 1), (100002, 2)]
original = list(source)
events.clear()
def reentrant(row):
    events.append(row[1])
    if row[1] == 0:
        source[0] = (-1, 99)
        assert sorted([2, 1]) == [1, 2]
    return row[0]
result = sorted(source, key=reentrant)
assert events == [0, 1, 2] and source[0] == (-1, 99)
for i in range(len(result)):
    assert result[i] is original[i]
print("reentry", events, source, result)

# Nonlong and special values must keep the old comparator path.
print("mixed", sorted([True, False, 1.25, -2, 10**20, 0.5]))
print("text", sorted(["界", "a", "", "é"]))
print("tuple", sorted([(1, 2), (1, 0), (0, 5)]))
zeroes = [0.0, -0.0, 0.0, -0.0]
print("signed-zero", sorted(zeroes), sorted(zeroes, reverse=True))
nan0, nan1 = float("nan"), float("nan")
nans = sorted([nan0, nan1])
print("nan-reference", nans[0] is nan0, nans[1] is nan1)

class Key:
    def __init__(self, value):
        self.value = value
    def __lt__(self, other):
        events.append((self.value, other.value))
        return self.value < other.value
    def __eq__(self, other):
        raise AssertionError("sort cannot invoke equality")
a, b = Key(2), Key(1)
events.clear()
custom = sorted([a, b])
print("comparison", events, custom[0] is b, custom[1] is a)

marker = ValueError("same-marker")
class Throw:
    def __lt__(self, other):
        events.append("throw")
        raise marker
events.clear()
try:
    sorted([Throw(), Throw()])
except ValueError as error:
    print("throw", events, error is marker)
else:
    raise AssertionError("comparison error was dropped")

events.clear()
one = (100000, 0)
r = sorted([one], key=key)
print("singleton", events, r[0] is one)

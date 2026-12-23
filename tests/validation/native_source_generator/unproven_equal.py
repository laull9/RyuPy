# native-only 负控：实际运行期同文本、未经证的生成调用和真实替代 compile。
from sys import stdin

expected = "def invoice(units):\n    total = base\n    total += units * 2\n    total += units * 3\n    total += units * 5\n    return total"
incoming = stdin.read()
assert incoming == expected
events = []

def untrusted(name):
    events.append(name)
    return incoming

def issue(factory):
    return factory(untrusted("untrusted"), "invoice.generated.py", "exec")

try:
    issue(compile)
except NotImplementedError:
    assert events == ["untrusted"]
    print("same runtime text refused", events)
else:
    raise AssertionError("uncertified runtime text received authority")

def replacement(source, filename, mode):
    events.append(("replacement", filename, mode))
    return source

assert issue(replacement) == expected
assert events == ["untrusted","untrusted",("replacement","invoice.generated.py","exec")]
print("replacement preserved", events)

# 字符串来自公共可变槽且未证明来源，不能以内容等值认领已经发射的 code body。
cache = {"source": incoming}
try:
    compile(cache["source"], "invoice.generated.py", "exec")
except NotImplementedError:
    print("public dictionary equal text refused")
else:
    raise AssertionError("unproven public slot received authority")

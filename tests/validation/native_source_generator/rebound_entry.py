# native-only：公开动态绑定恢复到原函数仍不是已签发的直接来源。
events = []

def original(name):
    events.append(("original", name))
    return "def invoice(units):\n    total = base\n    total += units * 2\n    total += units * 3\n    total += units * 5\n    return total"

def replacement(name):
    events.append(("replacement generator", name))
    return "def invoice(units):\n    total = base\n    total += units * 2\n    total += units * 3\n    total += units * 5\n    return total"

def other_compile(source, filename, mode):
    events.append(("replacement compile", filename, mode))
    return source

builder = original

def issue(factory):
    return factory(builder("invoice"), "invoice.generated.py", "exec")

for target in (original, replacement, original):
    builder = target
    events.clear()
    try:
        issue(compile)
    except NotImplementedError:
        print("dynamic builder refused", events)
    else:
        raise AssertionError("mutable generator slot received code authority")
    actual = issue(other_compile)
    assert actual.startswith("def invoice")
    print("actual replacements", events)

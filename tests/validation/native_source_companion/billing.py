# 非第三方领域：真实费率生成、独立普通编译桥；直接静态生成仍是阳性控制。
events = []
source_fails = False
bridge_fails = False

class Interrupted(Exception):
    pass

source_sentinel = Interrupted("source stopped")
bridge_sentinel = Interrupted("bridge stopped")

def observe(name):
    events.append(("generator", name))
    print("generator effect", name)
    if source_fails:
        raise source_sentinel

def build_invoice(name, rates):
    observe(name)
    lines = ["def " + name + "(units):", "    total = base"]
    for rate in rates:
        lines.append(f"    total += units * {rate}")
    lines.append("    return total")
    return "\n".join(lines)

def direct(factory):
    return factory(build_invoice("invoice", (2, 3, 5)), "invoice.indirect.py", "exec")

def bridge(source, factory):
    events.append("bridge")
    print("bridge effect")
    if bridge_fails:
        raise bridge_sentinel
    return factory(source, "invoice.indirect.py", "exec")

def issue(factory):
    return bridge(build_invoice("invoice", (2, 3, 5)), factory)

def replacement(source, filename, mode):
    events.append(("replacement compile", filename, mode))
    return source

def replacement_bridge(source, factory):
    events.append("replacement bridge")
    return source, factory is compile

def dynamic_wrapper(wrapper, factory):
    return wrapper(build_invoice("invoice", (2, 3, 5)), factory)

def run_code(code):
    g1, g2 = {"base": 100}, {"base": 250}
    l1, l2 = {}, {}
    exec(code, g1, l1)
    exec(code, g2, l2)
    first, second = l1["invoice"], l2["invoice"]
    assert first.__globals__ is g1 and second.__globals__ is g2
    assert first is not second and first.__code__ is second.__code__
    assert "invoice" not in g1 and "invoice" not in g2
    print("owner", code.co_filename, code.co_name, first(4), second(7))
    return first

expected = build_invoice("invoice", (2, 3, 5))
events.clear()
control = direct(compile)
run_code(control)
assert events == [("generator", "invoice")]
print("direct control", events)

events.clear()
assert issue(replacement) == expected
assert events == [("generator", "invoice"), "bridge", ("replacement compile", "invoice.indirect.py", "exec")]
print("replacement compile", events)

events.clear()
assert dynamic_wrapper(replacement_bridge, compile) == (expected, True)
assert events == [("generator", "invoice"), "replacement bridge"]
print("replacement wrapper", events)

events.clear()
source_fails = True
try:
    issue(replacement)
except Interrupted as error:
    assert error is source_sentinel and events == [("generator", "invoice")]
    print("source stop", error is source_sentinel, events)
else:
    raise AssertionError("source exception consumed")
source_fails = False

events.clear()
bridge_fails = True
try:
    issue(replacement)
except Interrupted as error:
    assert error is bridge_sentinel and events == [("generator", "invoice"), "bridge"]
    print("bridge stop", error is bridge_sentinel, events)
else:
    raise AssertionError("bridge exception consumed")
bridge_fails = False

events.clear()
first_code = issue(compile)
assert events == [("generator", "invoice"), "bridge"]
first = run_code(first_code)
events.clear()
second_code = issue(compile)
second = run_code(second_code)
assert first_code is not second_code and first.__code__ is not second.__code__
assert events == [("generator", "invoice"), "bridge"]
print("indirect complete", first(1), second(4), events)

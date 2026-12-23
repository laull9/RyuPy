# ryupy: pending
# 非第三方领域：有限费率规则由实际源生成器组装为函数，不靠固定源码字面量或动态解释业务。
events = []
fail = False

class BuildInterrupted(Exception):
    pass

sentinel = BuildInterrupted("invoice generation stopped")

def observe(name):
    events.append(("source", name))
    if fail:
        raise sentinel

def build_invoice(name, rates):
    observe(name)
    lines = ["def " + name + "(units):", "    total = base"]
    for rate in rates:
        lines.append(f"    total += units * {rate}")
    lines.append("    return total")
    return "\n".join(lines)

def issue(factory):
    return factory(build_invoice("invoice", (2, 3, 5)), "invoice.generated.py", "exec")

def replacement(source, filename, mode):
    events.append(("replacement", filename, mode))
    return source

# 实际生成过程的观察控制；不会用这些打印的等值文本取得任何编译授权。
expected = build_invoice("invoice", (2, 3, 5))
print("billing source", expected, events)
events.clear()
code = issue(compile)
assert events == [("source", "invoice")]
assert code.co_filename == "invoice.generated.py" and code.co_name == "<module>"
g1 = {"base": 100}
g2 = {"base": 250}
l1 = {}
l2 = {}
exec(code, g1, l1)
exec(code, g2, l2)
first = l1["invoice"]
second = l2["invoice"]
assert first.__globals__ is g1 and second.__globals__ is g2
assert first.__code__ is second.__code__ and first is not second
assert "invoice" not in g1 and "invoice" not in g2
print("invoice", first(4), second(7), events)
g1["base"] = 7
print("retained owner", first(3), second(3))
events.clear()
other = issue(compile)
assert code is not other and events == [("source", "invoice")]
fresh_local = {}
exec(other, g1, fresh_local)
assert fresh_local["invoice"].__code__ is not first.__code__
print("fresh code", fresh_local["invoice"](2), events)

# 真实替换调用对象；生成器仍执行，并把原始实参完整交给替代 callable。
events.clear()
actual = issue(replacement)
assert actual == expected and events == [("source", "invoice"), ("replacement", "invoice.generated.py", "exec")]
print("replacement", actual == expected, events)

# 生成器的真实前缀副作用/异常不能被提前编译或优化删除，也不能调用替代对象。
events.clear()
fail = True
try:
    issue(replacement)
except BuildInterrupted as error:
    assert error is sentinel and events == [("source", "invoice")]
    print("source exception", error is sentinel, events)
else:
    raise AssertionError("source callback exception suppressed")
fail = False
print("billing complete", issue(compile).co_filename)

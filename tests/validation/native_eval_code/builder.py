# 发行方只产生编译代码对象，不携带消费者的 globals 或 locals。
def prepare():
    return compile("first = price\ndef item(n):\n    return tax + n + unit\nnext_value = item(2)", "order-schema.py", "exec")
def token_plan():
    return compile("prefix = 3\nvalue = token", "lookup-schema.py", "exec")
def callback_plan():
    return compile("def apply(operation, plan, ns):\n    return operation(plan, ns)", "runner.py", "exec")

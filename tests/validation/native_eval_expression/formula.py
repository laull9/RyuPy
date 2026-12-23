# 业务规则在构建端冻结，调用者提供本次报价和税率。
def price_schema():
    return compile("quote * multiplier + adjustment", "pricing-rule.py", "eval")
def select_schema(choose):
    return compile("convert(signal) + offset" if choose() else "fallback[band]", "sensor-rule.py", "eval")
def shared(mode):
    # 两种模式原文和文件名完全一致，但根 code 的返回合同不同。
    if mode:
        return compile("scale + 2", "same.py", "eval")
    return compile("scale + 2", "same.py", "exec")
def constants():
    return compile("(702, 'wide stamp!')", "constant-rule.py", "eval")
def failure():
    return compile("scale + missing", "failure-rule.py", "eval")

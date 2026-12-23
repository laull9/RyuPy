# 普通导入模块生成器：首切未签发写代际/跨实例来源，不据名称或等字串授予。
events = []

def build(name, fields):
    events.append(name)
    parts = []
    for field in fields:
        parts.append("record['" + field + "']")
    return "def " + name + "(record):\n    return (" + ", ".join(parts) + ")"

def issue(factory):
    return factory(build("project", ("temperature", "pressure")), "foreign.generated.py", "exec")

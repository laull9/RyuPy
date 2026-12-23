# 3.12 已验收真实备注根方法与新捕获协议的交互（非名称分派）。
events=[]
e=ValueError("x")
def replacement(x):
    events.append(("replacement",x))
def arg():
    e.add_note=replacement
    events.append("arg")
    return "one"
e.add_note(arg())
print(events,e.__notes__)
e.add_note("next")
print(events,e.__notes__)

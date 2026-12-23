# native-only边界：实际相同文本、值槽/参数/动态wrapper/公开恢复未携带私有源证据。
from sys import stdin

events=[]

def observe(name):
    events.append(("generator",name))

def build_record(name):
    observe(name)
    return "def " + name + "():\n    return value"

def direct(factory):
    return factory(build_record("record"), "record.indirect.py", "exec")

def bridge(source, factory):
    events.append("bridge")
    return factory(source, "record.indirect.py", "exec")

def replacement(source, filename, mode):
    events.append(("replacement compile", filename, mode))
    return source

def replacement_wrapper(source, factory):
    events.append("replacement wrapper")
    return source, factory is compile

def unknown_parameter(source, factory):
    return bridge(source, factory)

def unknown_wrapper(wrapper, factory):
    return wrapper(build_record("record"), factory)

alias=bridge

def call_alias(factory):
    return alias(build_record("record"), factory)

def refuse(label, action, expected_events):
    events.clear()
    try:
        action()
    except NotImplementedError:
        assert events==expected_events
        print("uncertified", label, events)
    else:
        raise AssertionError("unproven source authority: "+label)

expected=build_record("record")
incoming=stdin.read()
assert incoming==expected
events.clear()
code=direct(compile)
assert events==[("generator","record")]
g={"value":7}
l={}
exec(code,g,l)
print("direct compiled control",l["record"](),code.co_filename)

refuse("runtime same bytes", lambda:unknown_parameter(incoming,compile), ["bridge"])
refuse("dynamic wrapper",lambda:unknown_wrapper(bridge,compile),[("generator","record"),"bridge"])

escaped=build_record("record")
cache={"text":escaped}
refuse("escaped public value",lambda:bridge(cache["text"],compile),["bridge"])

refuse("dynamic alias",lambda:call_alias(compile),[("generator","record"),"bridge"])
alias=replacement_wrapper
events.clear()
assert call_alias(compile)==(expected,True)
assert events==[("generator","record"),"replacement wrapper"]
print("actual wrapper replacement",events)
alias=bridge
refuse("restored public alias",lambda:call_alias(compile),[("generator","record"),"bridge"])

events.clear()
assert unknown_parameter(incoming,replacement)==expected
assert events==["bridge",("replacement compile","record.indirect.py","exec")]
print("actual compile replacement",events)

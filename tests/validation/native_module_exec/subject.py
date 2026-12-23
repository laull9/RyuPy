# 原生普通模块，写入的所有名字必须属于这一个活实例。
import ledger
def namespace():
    return globals()
ns=globals()
key=10+len(ledger.held)
exec("initial=key\ndef capture():\n    return key\ndef record():\n    return 'module stamp!'")
ledger.held.append((ns,capture,record))
exec("def check():\n    if ledger.fail:\n        raise ValueError('one failed import')\nverified = check()")
def alternate(*args):
    ledger.events.append(args)
ns["exec"]=alternate
exec("should_not_run = 99")
ns.pop("exec")
orig_builtin=ns["__builtins__"]
ns.pop("__builtins__")
exec("after = key + 3")
was_original=orig_builtin is ns["__builtins__"]
exec("last = after + 1")

import builtins as native
from builtins import compile as saved_compile
from builtins import exec as saved_exec
text="score=7"
def plan(change):
    return native.compile("score=7" if change() else "score=9", "plan.py", "exec")
def original(g):
    return saved_exec("score=7",g)
def dynamic(source,g):
    return saved_exec(source,g)

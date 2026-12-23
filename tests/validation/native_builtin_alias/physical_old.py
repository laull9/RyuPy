# Admit the existing true builtin via an ordinary compiled call; old alias still cannot execute frozen source.
boot={}
exec("pass",boot)
from builtins import exec as action
g={"offset":4}
try:
    action("x=offset+8",g)
except NotImplementedError:
    print("old alias refused")
else:
    print("alias",g["x"])

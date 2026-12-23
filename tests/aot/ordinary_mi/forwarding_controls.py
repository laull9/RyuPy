"""有限具名转发：相同的 Python 源码交给两种 CPython 和真 CLI，独立记录真实类出处。"""
BASE_KEYS = {"end#End", "red#Base,end#End", "blue#Base,end#End"}
CASES = ("forward", "reverse", "before", "after", "upstream_after_capture", "wide", "duplicate",
         "inconsistent", "stale", "fresh_retry", "factory", "star", "conditional", "ambiguous")

def graph(case):
    if case in ("stale", "fresh_retry"):
        defs = """import state
class Base:
    def value(self): return 'base'
if not state.old:
    state.old=Base
    import early
    raise ValueError('retry')
"""
        return {"state": "old=None\n", "defs": defs, "early": "from defs import Base as Saved\n",
                "late": ("from early import Saved as First\n" if case == "stale" else "from defs import Base as First\n"),
                "end": "class End: pass\n",
                "join": "from late import First\nfrom end import End\nclass C(First,End): pass\n",
                "entry": """import state
try: import defs
except ValueError: print('failed')
import defs,early
print('generations',early.Saved is state.old,early.Saved is not defs.Base)
from join import C
print('captured',C.__bases__[0] is defs.Base,C().value())
"""}
    if case in ("wide", "duplicate", "inconsistent"):
        nodes="class A: pass\nclass B: pass\nclass E: pass\n"
        if case=="inconsistent":
            return {"nodes":nodes+"class X(A,B): pass\nclass Y(B,A): pass\n",
                    "ab":"from nodes import X as K,Y as L\n","bc":"from ab import L as P,K as Q\n",
                    "join":"from bc import P,Q\nclass Bad(Q,P): pass\n",
                    "entry":"from nodes import X,Y\ntry: import join\nexcept TypeError as e: print('bad','MRO' in str(e))\nprint(X.__bases__==tuple(reversed(Y.__bases__)))\n"}
        files={"nodes":nodes,"mid":"from nodes import A as J,B as K,E as L\n",
               "tail":"from mid import L as End,J as Begin,K as Middle\n"}
        if case=="wide":
            for i in range(5):
                files["h"+str(i)]="from "+("tail" if not i else "h"+str(i-1))+" import Begin,Middle,End\n"
            files["child"]="from h4 import End,Middle,Begin\nclass Triple(Middle,End,Begin): pass\n"
            files["entry"]="from nodes import A,B,E\nfrom child import Triple\nprint('triple',Triple.__mro__==(Triple,B,E,A,object))\n"
        else:
            files["other"]="from mid import J as Again\n"
            files["child"]="from tail import Begin\nfrom other import Again\nclass Dup(Begin,Again): pass\n"
            files["entry"]="try: import child\nexcept TypeError as e: print('actual duplicate',str(e))\n"
        return files
    if case not in CASES: raise ValueError(case)
    files = {
        "end":"class End:\n    def visit(self): return 'end'\n",
        "red":"from end import End\nclass Base(End):\n    def visit(self): return 'red/'+super().visit()\n",
        "blue":"from end import End\nclass Base(End):\n    def visit(self): return 'blue/'+super().visit()\n",
        "event":"print('load event')\nmark=1\n",
        "hub":"from event import mark\nfrom red import Base as R\nfrom blue import Base as B\n__all__=['B']\n",
        "left":"from hub import R as L\n", "right":"from hub import B as P\n",
    }
    if case=="upstream_after_capture":
        files["switch"]="import red,blue\nred.Base=blue.Base\nprint('upstream rebound')\n"
        files["left"]="from hub import R as L\nimport switch\n"
    if case in ("before","after"):
        files["switch"]="import left,blue\nleft.L=blue.Base\nprint('facade rebound')\n"
    if case in ("factory","star","conditional","ambiguous"):
        files["left"]={"factory":"from hub import R\ndef produce(): return R\nL=produce()\n","star":"from star_names import *\n","conditional":"if True:\n    from hub import R as L\n","ambiguous":"from hub import B as L,R as L\n"}[case]
        if case=="star": files["star_names"]="from hub import R as L\n"
    order="P,L" if case=="reverse" else "L,P"
    files["join"]="from left import L\n"+("import switch\n" if case=="before" else "")+"from right import P\nclass C("+order+"):\n    pass\nclass D(C): pass\n"
    files["entry"]=(("import switch\n" if case=="after" else "")+"""from hub import R,B
try:
    from join import C,D
except TypeError as e:
    print('caught',str(e))
else:
    print('actual',C.__bases__==("""+("B,R" if case=="reverse" else "R,B")+"""),D().visit(),C.__mro__[1] is """+("B" if case=="reverse" else "R")+""")
    R.visit=lambda self:'changed'
    print('after',D().visit())
""")
    return files

def keys(case):
    if case in ("stale","fresh_retry"): return {"defs#Base","end#End","join#C,defs#Base,end#End"}
    if case=="wide": return {"nodes#A","nodes#B","nodes#E","child#Triple,nodes#B,nodes#E,nodes#A"}
    if case=="duplicate":
        return {"nodes#A","child#Dup,nodes#A,nodes#A"}
    if case=="inconsistent":
        return {"nodes#A","nodes#B","nodes#X,nodes#A,nodes#B","nodes#Y,nodes#B,nodes#A","join#Bad,nodes#X,nodes#Y"}
    return BASE_KEYS|{"join#D,join#C","join#C,"+("blue#Base,red#Base" if case=="reverse" else "red#Base,blue#Base")}

def expect(case):
    if case in ("factory","star","conditional","ambiguous"): return "static"
    if case=="stale": return b"failed\ngenerations True True\n"
    if case=="after": return b"load event\nfacade rebound\n"
    return None

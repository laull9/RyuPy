"""透明普通包只作为类父边中转；相同业务源码用于两个 CPython、默认 JIT 及搬迁 AOT。"""
CASES=("plain","inverse","frozen","after_rebind","none","changed_path","spec_hook","module_hook","retry","active","replace_cache","group","no_location","dynamic","relative_initial","relative_redirect","relative_file","relative_sibling")
def graph(case):
    if case not in CASES: raise ValueError(case)
    files={
        "demand.py":"def label(): return globals()['__name__']\n",
        "typesrc.py":"class Root:\n    def pick(self): return 'root'\nclass Peer:\n    def pick(self): return 'peer'\n",
        "door/core.py":"from typesrc import Root as Published\n",
        "door/__init__.py":"from door.core import Published as Public\n",
        "door/Public.py":"print('executed competing child')\nvalue=9\n",
        "reader.py":"from door import Public as Saved\n",
        "relay.py":"from reader import Saved as Base\n",
        "join.py":"from relay import Base\nfrom typesrc import Peer\nclass Both(Base,Peer): pass\n",
    }
    start="from demand import label\nprint('context',label())\n"
    finish="from join import Both\nfrom typesrc import Peer,Root\nprint('class',Both.__bases__==(Root,Peer),Both().pick())\n"
    if case=="inverse":
        files["join.py"]=files["join.py"].replace("Both(Base,Peer)","Both(Peer,Base)")
        finish=finish.replace("==(Root,Peer)","==(Peer,Root)")
    if case=="frozen": start+="from reader import Saved\nimport door\ndoor.Public=None\nprint('saved',Saved is not None)\n"
    if case=="after_rebind":
        files["another.py"]="class Root:\n    def pick(self): return 'other'\n"
        start+="import door,another\ndoor.Public=another.Root\nprint('rebound')\n"
    if case=="none":
        start+="import door\ndoor.Public=None\nimport reader\nprint('read-none',reader.Saved is None)\n"
        finish="try: import join\nexcept TypeError: print('invalid base')\n"
    if case=="changed_path":start+="import door\ndoor.__path__=[]\nprint('changed path')\n"
    if case=="module_hook":start+="import door\ndef no_read(name):\n    print('unwanted module getter',name)\n    return None\ndoor.__getattr__=no_read\nprint('installed module hook')\n"
    if case=="spec_hook":
        start+="import door\nclass Trap:\n    def __bool__(self):\n        print('unwanted spec protocol')\n        return True\ndoor.__spec__._set_fileattr=Trap()\nprint('changed spec field')\n"
    if case=="retry":
        files["ledger.py"]="count=0\n"
        files["once.py"]="import ledger\nledger.count=ledger.count+1\nif ledger.count==1: raise ValueError('retry')\n"
        files["door/__init__.py"]+="import once\n"
        start+="try: import door\nexcept ValueError: print('failed once')\nimport door,ledger\nprint('new try',ledger.count)\n"
    if case=="active":
        files["door/__init__.py"]+="import touching\n"
        files["touching.py"]="from reader import Saved\nprint('during',Saved.__name__)\n"
        start+="import door\n"
    if case=="replace_cache":
        start+="import types,sys,door\nfrom typesrc import Root\nfake=types.ModuleType('door')\nfake.Public=Root\nsys.modules['door']=fake\nprint('replaced')\n"
    if case=="group":files["reader.py"]="from door import Public as Saved,Child\n"; files["door/Child.py"]="import door,typesrc\ndoor.Public=typesrc.Peer\n"
    if case=="group":finish="try: import join\nexcept TypeError: print('duplicate')\n"
    if case=="dynamic":files["door/__init__.py"]="from typesrc import Root\nPublic=Root\n"
    if case=="no_location": start="";del files["demand.py"],files["door/Public.py"]
    if case in ("relative_initial","relative_redirect"):
        files["door/__init__.py"]="from .core import Published as Public\n"
    if case=="relative_redirect":
        files["door/__init__.py"]="import redirect\n"+files["door/__init__.py"]+"import restore\n"
        files["redirect.py"]="import door\ndoor.__package__='alt'\n"
        files["restore.py"]="import door\ndoor.__package__='door'\n"
        files["alt/__init__.py"]=""
        files["alt/core.py"]="from other import Root as Published\n"
        files["other.py"]="class Root:\n    def pick(self): return 'other'\n"
        start="import alt.core\n"+start
    if case=="relative_file":
        files["door/core.py"]="from .middle import Published\n"
        files["door/middle.py"]="from typesrc import Root as Published\n"
    if case=="relative_sibling":
        files["right/__init__.py"]=""
        files["right/base.py"]="from typesrc import Peer\n"
        files["right/hop.py"]="from .base import Peer\n"
        files["right/node.py"]="from right.hop import Peer\nclass Other(Peer): pass\n"
        files["join.py"]=files["join.py"].replace("from typesrc import Peer","from right.node import Other as Peer")
        finish=finish.replace("from typesrc import Peer,Root","from typesrc import Root\nfrom right.node import Other as Peer")
    files["entry.py"]=start+finish
    return files

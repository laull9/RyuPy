"""普通类中读取真实模块值；两种 C3 顺序、实例绑定、动态同名、未支持的描述符。"""
BASE={"defs":"from builtins import dict as default_factory\ndef chooser(self): return self\n","origin":"from defs import default_factory as build, chooser as method\nclass Root:\n    factory=build\n    frozen=method\n    twin=frozen\n    build=23\n    local=build\n","a":"from origin import Root as Base\nclass A(Base):\n    maker=list\n","b":"from origin import Root as Base\nclass B(Base):\n    maker=tuple\n","join":"from a import A\nfrom b import B\nclass Z(ORDER): pass\n","entry":"""from join import Z
from origin import Root
from a import A
from b import B
from defs import chooser
import defs,origin
z=Z()
print('before',Root.factory is dict,z.factory is dict,z.factory() is not z.factory(),Root.local)
print('bound',Root.frozen is chooser,Root.twin is chooser,z.frozen() is z,z.twin() is z)
print('mro',z.maker is A.maker,z.maker is B.maker,z.maker([3,8]))
defs.default_factory=tuple
origin.method=None
print('frozen',z.factory is dict,z.frozen() is z)
z.factory='manual'
print('shadow',z.factory,Root.factory is dict)
del z.factory
print('again',z.factory is dict)
"""}

def graph(case):
    files={n:v.replace("ORDER","B,A" if case=="inverse" else "A,B") for n,v in BASE.items()}
    if case in ("forward","inverse"):
        files["defs"]="from builtins import dict as default_factory\nstable=28\n"
        files["origin"]="from defs import default_factory as build, stable as marker\nclass Root:\n    factory=build\n    frozen=marker\n    twin=frozen\n    build=23\n    local=build\n"
        files["entry"]="""from join import Z
from origin import Root
from a import A
from b import B
import defs,origin
z=Z()
print('before',Root.factory is dict,z.factory is dict,z.factory() is not z.factory(),Root.local)
print('scalar',Root.frozen,Root.twin,z.frozen)
print('mro',z.maker is A.maker,z.maker is B.maker,z.maker([3,8]))
defs.default_factory=tuple
origin.marker=51
print('frozen',z.factory is dict,z.frozen)
z.factory='manual'
print('shadow',z.factory,Root.factory is dict)
del z.factory
print('again',z.factory is dict)
"""
    if case in ("foreign_type","custom_setname","live_builtin","unproven","call_rhs","compiled_function","native_function","retry"):
        files.update(a="from origin import Root as Base\nclass A(Base): pass\n",
            b="from origin import Root as Base\nclass B(Base): pass\n",
            entry="from join import Z\nz=Z()\nprint('read',z.field is z)\n")
    if case=="foreign_type":
        files["defs"]="class Token: pass\nthing=Token\n"
        files["origin"]="from defs import thing as incoming\nprint('module entered')\nclass Root:\n    field=incoming\n"
        files["entry"]="from join import Z\nfrom defs import thing\nprint('type',Z.field is thing)\n"
    elif case=="custom_setname":
        files["defs"]="class Token:\n    def __set_name__(self,owner,name): print('named',owner.__name__,name)\n    def __get__(self,instance,owner):\n        print('descriptor read')\n        return instance\nthing=Token()\n"
        files["origin"]="from defs import thing as incoming\nprint('module entered')\nclass Root:\n    field=incoming\n"
    elif case in ("compiled_function","native_function","retry"):
        files["origin"]="from defs import incoming\nprint('module entered')\nclass Root:\n    field=incoming\n"
        if case=="native_function":
            files["defs"]="from math import sqrt as incoming\n"
            files["entry"]="from join import Z\nfrom math import sqrt\nprint('native',Z.field is sqrt,Z().field(9))\n"
        elif case=="compiled_function":
            files["defs"]="def incoming(self): return self\n"
            files["entry"]="from join import Z\nfrom defs import incoming\nz=Z()\nprint('compiled',Z.field is incoming,z.field() is z)\n"
        else:
            files["state"]="old=None\nepoch=0\n"
            files["defs"]="import state\ndef incoming(self): return self\nif state.epoch==0:\n    state.old=incoming\n    state.epoch=1\n    raise ValueError('retry')\n"
            files["entry"]="import state\ntry:\n    import defs\nexcept ValueError:\n    print('first failed')\nimport defs\nprint('distinct',state.old is not defs.incoming)\ndefs.incoming=state.old\nfrom join import Z\nz=Z()\nprint('old',Z.field is state.old,z.field() is z)\n"
    elif case=="live_builtin":
        del files["defs"]
        files["origin"]="import switch\nclass Root:\n    field=dict\n"
        files["switch"]="import origin\norigin.dict=list\n"
        files["entry"]="from join import Z\na=Z()\nprint('live',Z.field is list,a.field is list,a.field((4,6)))\n"
    elif case=="unproven":
        files["origin"]="class Root:\n    field=missing\nfrom defs import chooser as missing\n"
        files["entry"]="try:\n    import join\nexcept NameError as e:\n    print(type(e).__name__)\n"
    elif case=="call_rhs":
        files["origin"]="from defs import build\nclass Root:\n    field=build()\n"
        files["defs"]="def build():\n    print('make called')\n    return 'value'\n"
        files["entry"]="from join import Z\nprint(Z.field)\n"
    elif case not in ("forward","inverse"):raise ValueError(case)
    return files

def output(case):
    if case=="foreign_type":return b"module entered\ntype True\n"
    if case=="custom_setname":return b"module entered\nnamed Root field\ndescriptor read\nread True\n"
    if case=="live_builtin":return b"live True True [4, 6]\n"
    if case=="compiled_function":return b"module entered\ncompiled True True\n"
    if case=="native_function":return b"module entered\nnative True 3.0\n"
    if case=="retry":return b"first failed\ndistinct True\nmodule entered\nold True True\n"
    if case=="unproven":return b"NameError\n"
    if case=="call_rhs":return b"make called\nvalue\n"
    return (b"before True True True 23\nscalar 28 28 28\nmro "
        +(b"True False [3, 8]" if case=="forward" else b"False True (3, 8)")
        +b"\nfrozen True 28\nshadow manual True\nagain True\n")

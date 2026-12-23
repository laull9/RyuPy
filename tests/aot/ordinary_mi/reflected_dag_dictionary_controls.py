"""真实普通C3形状、唯一实例字典权威及已存在的布局/代际边界。所有预计由双CP即时生成。"""
CASES=("leftfirst","rightfirst","independent","mixed_plain","plain_control","property","read_fallback","parent_pollution","fixed","empty","late_hook","stale","duplicate","contradict","own_child")
POSITIVE={"leftfirst","rightfirst","independent","mixed_plain","plain_control","property","read_fallback","duplicate","contradict"}
STATIC={"fixed","empty"}
def graph(case):
    if case not in CASES: raise ValueError(case)
    f={"root":"class Origin:\n    def path(self): return 'root'\n    def mapping(self): return self.__dict__\n",
       "left":"from root import Origin\nclass Twin(Origin):\n    def path(self): return 'left/'+super().path()\n",
       "right":"from root import Origin\nclass Twin(Origin):\n    def path(self): return 'right/'+super().path()\n",
       "join":"from left import Twin as L\nfrom right import Twin as R\nclass Pair(L,R): pass\nclass Child(Pair): pass\n",
       "entry":"from join import Child,Pair,L,R\nfrom root import Origin\nfirst=Child();second=Child()\nfirst.x=1;first.y=2\nsaved=first.mapping()\nsaved['x']=7;saved['new']=8\nfirst.y=3;del first.new\nprint('order',first.path(),Pair.__mro__==(Pair,L,R,Origin,object))\nprint('dict',saved is first.__dict__,saved is vars(first),list(saved),saved['y'],first.x,second.mapping(),saved is not second.mapping())\nsaved[42]='nonstring'\nfirst.__dict__={'key':8}\nprint('replace',first.mapping()['key'],saved['x'],saved[42],first.mapping() is saved)\ndel first.__dict__\nprint('clear',first.mapping(),saved['x'])\n"}
    if case=="rightfirst":
        f["join"]=f["join"].replace("Pair(L,R)","Pair(R,L)")
        f["entry"]=f["entry"].replace("Pair,L,R,Origin","Pair,R,L,Origin")
    if case in ("independent","mixed_plain","parent_pollution"):
        f["left"]="class Twin:\n    def path(self): return 'left/'+super().path()\n    def mapping(self): return self.__dict__\n"
        f["right"]="class Twin:\n    def path(self): return 'right'\n"
        if case=="independent":f["right"]+="    def other_mapping(self): return self.__dict__\n"
        del f["root"]
        f["entry"]=f["entry"].replace("from root import Origin\n","").replace("Pair,L,R,Origin,object","Pair,L,R,object")
        if case=="independent":f["entry"]+="print('same owner dict',first.mapping() is first.other_mapping())\n"
    if case=="plain_control":
        f["root"]=f["root"].replace("    def mapping(self): return self.__dict__\n","")
        f["entry"]="from join import Child,Pair,L,R\nfrom root import Origin\nx=Child();y=Child()\nx.value=5\nfor i in range(4): x.value=x.value+1\nprint('plain',x.path(),x.value,hasattr(y,'value'),Pair.__mro__==(Pair,L,R,Origin,object))\n"
    if case=="property":
        f["root"]+="    @property\n    def value(self): return 42\n"
        f["entry"]+="first.__dict__['value']=8\nprint('descriptor',first.value,first.__dict__['value'])\n"
    if case in ("fixed","empty"):
        f["root"]=f["root"].replace("class Origin:\n","class Origin:\n    __slots__="+("('token',)" if case=="fixed" else "()")+"\n")
        if case=="fixed":f["entry"]+="first.token=4\nprint('fixed',first.token,'token' in first.__dict__)\n"
    if case=="read_fallback":
        f["entry"]+="def missing(self,name): return name+'!'\nChild.__getattr__=missing\nprint('fallback',first.absent,first.mapping())\n"
    if case=="parent_pollution":
        f["entry"]+="""
from right import Twin as Plain
saved_method=first.path
try:
    Plain.__dict__={'poison':1}
except (AttributeError,TypeError,NotImplementedError):
    print('write refused')
else:
    print('plain changed')
    try: print('read',first.mapping())
    except NotImplementedError: print('read refused')
    try: print('saved method',saved_method())
    except NotImplementedError: print('saved method refused')
    try: print('fresh method',first.path())
    except NotImplementedError: print('fresh method refused')
    try:
        Child()
        print('construct accepted')
    except NotImplementedError: print('construct refused')
    try:
        first.x=10
        print('write accepted')
    except NotImplementedError: print('write refused on child')
    del Plain.__dict__
    print('restored',first.path(),first.mapping())
"""
    if case=="late_hook":
        f["entry"]+="def missing(self,name): return name+'!'\nOrigin.__getattr__=missing\nprint('hook',first.absent)\n"
    if case=="stale":
        f["ledger"]="first=True\nold=None\n"
        f["root"]="import ledger\n"+f["root"]+"if ledger.first:\n    ledger.old=Origin\n    ledger.first=False\n    raise ValueError('retry')\n"
        f["entry"]="import ledger\ntry: import root\nexcept ValueError: print('failed')\nimport root\nprint('fresh',root.Origin is not ledger.old)\nroot.Origin=ledger.old\n"+f["entry"]
    if case=="duplicate":
        f["join"]=f["join"].replace("Pair(L,R)","Pair(L,L)")
        f["entry"]="try: import join\nexcept TypeError as e: print('duplicate',type(e).__name__,'duplicate' in str(e))\n"
    if case=="contradict":
        f["join"]=f["join"].replace("class Child(Pair): pass","class Reverse(R,L): pass\nclass Child(Pair,Reverse): pass")
        f["entry"]="try: import join\nexcept TypeError as e: print('inconsistent',type(e).__name__,'MRO' in str(e))\n"
    if case=="own_child":
        f["root"]=f["root"].replace("    def mapping(self): return self.__dict__\n","")
        f["join"]=f["join"].replace("class Pair(L,R): pass","class Pair(L,R):\n    def mapping(self): return self.__dict__")
    return f

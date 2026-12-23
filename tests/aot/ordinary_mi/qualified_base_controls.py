"""实际模块属性父表达式，不把代理、重绑、同名类或旧失败执行当作真实模块。"""
CASES=("forward","inverse","local","facade","frozen","wrong_object","wrong_module","proxy","hook","inconsistent","duplicate","active","failed","failed_receiver","static_rebind")
ACCEPTED={"forward","inverse","local","facade","frozen","inconsistent","duplicate","active"}
STATIC={"static_rebind"}
MODULE_DENIED={"wrong_module","proxy","hook","failed_receiver"}
DENIED={"wrong_object","failed"}
def graph(case):
    if case not in CASES: raise ValueError(case)
    f={"red":"class Root:\n    def pick(self): return 'red'\n","blue":"class Root:\n    def pick(self): return 'blue'\n","client":"import red as bank\nimport blue as second\nclass Both(bank.Root,second.Root): pass\n",
       "entry":"from client import Both\nfrom red import Root as Red\nfrom blue import Root as Blue\nprint('bases',Both.__bases__==(Red,Blue),Both().pick(),Both.__mro__==(Both,Red,Blue,object))\n"}
    if case=="inverse":
        f["client"]=f["client"].replace("bank.Root,second.Root","second.Root,bank.Root")
        f["entry"]=f["entry"].replace("(Red,Blue)","(Blue,Red)").replace("(Both,Red,Blue,object)","(Both,Blue,Red,object)")
    elif case=="local":
        del f["blue"]
        f["client"]="import red\nclass Local:\n    def pick(self): return 'local'\nclass Both(Local,red.Root): pass\n"
        f["entry"]="from client import Both,Local\nfrom red import Root\nprint('bases',Both.__bases__==(Local,Root),Both().pick(),Both.__mro__==(Both,Local,Root,object))\n"
    elif case=="facade":
        f["relay"]="from red import Root\n"
        f["client"]=f["client"].replace("import red as bank","import relay as bank")
    elif case in ("frozen","wrong_object","wrong_module","proxy","hook"):
        if case in ("frozen","wrong_object"):
            f["switch"]="import red,blue\nred.Root=blue.Root\nprint('changed class')\n"
        elif case=="wrong_module":
            f["switch"]="import client,blue\nclient.bank=blue\nprint('changed receiver')\n"
        elif case=="proxy":
            f["switch"]="import client,red\nclass Proxy:\n    def __getattr__(self,key):\n        print('getter',key)\n        return red.Root\nclient.bank=Proxy()\nprint('installed proxy')\n"
        else:
            f["switch"]="import red\ndef lookup(name):\n    print('module hook',name)\n    return None\nred.__getattr__=lookup\nprint('installed hook')\n"
        c=f["client"]
        if case=="frozen":
            f["client"]=c+"import switch\n"
            f["entry"]="from client import Both\nfrom red import Root\nprint('frozen',Both.__bases__[0] is not Root,Both().pick())\n"
        elif case in ("wrong_object","wrong_module"):
            f["client"]=c.replace("class Both(bank.Root,second.Root): pass","import switch\nclass Both(bank.Root,second.Root): pass")
            f["entry"]="try: import client\nexcept TypeError: print('duplicate')\n"
        else: f["client"]=c.replace("class Both","import switch\nclass Both")
        if case=="hook": f["entry"]="import client\nprint('still',client.Both().pick())\n"
    elif case in ("inconsistent","duplicate"):
        original=f["client"]
        if case=="inconsistent":
            f["client"]=original+"class Inverse(second.Root,bank.Root): pass\n"
            f["bad"]="import client\nclass Wrong(client.Both,client.Inverse): pass\n"
        else:
            del f["blue"],f["client"]
            f["bad"]="import red\nclass Wrong(red.Root,red.Root): pass\n"
        f["entry"]="try: import bad\nexcept TypeError as error: print(type(error).__name__,'duplicate' in str(error),'MRO' in str(error))\n"
    elif case=="active":
        f["red"]+="print('published root')\nimport client\n"
        f["entry"]="import red\n"+f["entry"]
    elif case=="failed_receiver":
        f["state"]="first=True\nkept=None\n"
        f["red"]="import state\n"+f["red"]+"if state.first:\n    import red\n    state.kept=red\n    state.first=False\n    raise ValueError('retry')\n"
        f["switch"]="import client,state\nclient.bank=state.kept\nprint('old receiver')\n"
        f["client"]=f["client"].replace("class Both","import switch\nclass Both")
        f["entry"]="import state\ntry: import red\nexcept ValueError: print('failed')\nimport red\nprint('module distinct',red is not state.kept)\n"+f["entry"]
    elif case=="failed":
        f["state"]="first=True\nkept=None\n"
        f["red"]="import state\n"+f["red"]+"if state.first:\n    state.kept=Root\n    state.first=False\n    raise ValueError('retry')\n"
        f["entry"]="import state\ntry: import red\nexcept ValueError: print('failed')\nimport red\nprint('fresh',red.Root is not state.kept)\nred.Root=state.kept\n"+f["entry"]
    elif case=="static_rebind":
        f["client"]=f["client"].replace("class Both(bank.Root,second.Root): pass","bank=second\nclass Both(bank.Root,second.Root): pass")
        f["entry"]="try: import client\nexcept TypeError: print('duplicate')\n"
    return f

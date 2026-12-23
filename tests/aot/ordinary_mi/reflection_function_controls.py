"""运行时字典可变，并不意味着任意放进去的函数获得本次原生定义凭据。"""
CASES=("live","latent","opaque","frozen","other","detached","manual","custom_builtins","failed_current","failed_old")
ACCEPTED={"live","latent","opaque","frozen","failed_current"}
def graph(case):
    if case not in CASES: raise ValueError(case)
    f={"producer":"phase=7\ndef read(self): return phase\n","origin":"from producer import read\nprint('module entered')\nclass Root:\n    field=read\n","a":"from origin import Root as Base\nclass A(Base): pass\n","b":"from origin import Root as Base\nclass B(Base): pass\n","join":"from a import A\nfrom b import B\nclass Z(A,B): pass\n"}
    head="from producer import read as callback\nimport operator\n"
    if case=="live":head+="try:\n    ns=callback.__globals__\n    ns['phase']=19\n    print('reflected',callback(None))\nexcept NotImplementedError: print('legacy unavailable')\n"
    elif case=="latent":head+="enabled=False\nif enabled:\n    print('inactive reflect',callback.__globals__)\nprint('inactive')\n"
    elif case=="opaque":head+="enabled=False\nif enabled:\n    print('inactive opaque',operator.attrgetter('__globals__')(callback))\nprint('opaque')\n"
    elif case in ("failed_current","failed_old"):
        f["ledger"]="epoch=0\nold=None\ndef publish(fn):\n    global old\n    if epoch==0: old=fn\ndef finish():\n    global epoch\n    epoch=epoch+1\n    if epoch==1: raise ValueError('first')\n"
        f["producer"]="import ledger\nphase=ledger.epoch\ndef read(self): return phase\nledger.publish(read)\nledger.finish()\n"
        f["wrapper"]="import ledger\nif ledger.epoch==0: import producer\n"
        head="import ledger\ntry: import wrapper\nexcept ValueError: print('failed')\n"+head+"ns=callback.__globals__\nprint('generations',ledger.old(None),callback(None),ledger.old.__globals__ is not ns)\n"
        if case=="failed_old":head+="ns['read']=ledger.old\n"
    else:
        head+="import producer\nns=callback.__globals__\nns['phase']=19\nprint('reflected',callback(None))\n"
        if case in ("frozen","other"):
            f["other"]="phase=41\ndef read(self): return phase\n"
            replace="import other\nother.read.__module__='producer'\n"
            if case=="other":head+=replace+"ns['read']=other.read\n"
            else:
                f["switch"]=replace+"import producer\nproducer.read=other.read\n"
                f["origin"]=f["origin"].replace("print('module entered')","import switch\nprint('module entered')")
        elif case=="detached":
            head+="import importlib.util\noutside=importlib.util.module_from_spec(producer.__spec__)\nproducer.__spec__.loader.exec_module(outside)\noutside.phase=37\nprint('outside',outside.read(None),outside.read.__globals__ is ns)\nns['read']=outside.read\n"
        elif case=="manual":
            head+="producer.__spec__.loader.exec_module(producer)\nprint('manual',callback is not producer.read,ns is producer.read.__globals__)\n"
        elif case=="custom_builtins":f["producer"]="__builtins__={}\n"+f["producer"]
    f["entry"]=head+"from join import Z\nprint('class',Z.field is callback,Z().field())\n"
    return f

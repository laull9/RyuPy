"""运行前写入独立目录；不修改编译器或模块资格。"""
def graph(kind, fixture):
    f=fixture["graph"]("fresh_retry")
    if kind=="original_fresh":return f
    if kind=="original_stale":return fixture["graph"]("retry")
    if kind in ("direct_globals","cyclic_fresh","cyclic_stale","reexecuted","alias_during_reexec","custom_builtins"):
        if kind in ("cyclic_fresh","cyclic_stale"):
            f["defs"]="import state\nphase=8 if state.epoch==0 else 13\ndef incoming(self): return phase\nimport watcher\nif state.epoch==0:\n    state.epoch=1\n    raise ValueError('first')\n"
            f["watcher"]="from defs import incoming as observed\nsaved=observed\nobserved=None\n"
            f["entry"]="try: import defs\nexcept ValueError: print('failed')\nimport watcher,defs\nprint('cycle',watcher.saved(None),defs.incoming(None),watcher.saved is not defs.incoming)\n"+("defs.incoming=watcher.saved\n" if kind=="cyclic_stale" else "")+"from join import Z\nprint('value',Z().field())\n"
        else:
            f["defs"]="ns=globals()\n"+("__builtins__={}\n" if kind=="custom_builtins" else "")+"phase=3\ndef incoming(self): return phase\n"
            if kind in ("direct_globals","custom_builtins"):
                f["entry"]="import defs\nprint('defined',defs.incoming(None))\ndefs.ns['phase']=7\nfrom join import Z\nprint('direct',Z().field(),Z.field is defs.incoming)\n"
            elif kind=="reexecuted":
                f["entry"]="import defs\nfirst=defs.incoming\ndefs.__spec__.loader.exec_module(defs)\nprint('same state',first is not defs.incoming,first.__globals__ is defs.incoming.__globals__)\nfrom join import Z\nprint('manual',Z().field())\n"
            else:
                f["origin"]="from defs import incoming as f\nimport switch\nclass Root:\n    field=f\n"
                f["switch"]="import defs\ndefs.__spec__.loader.exec_module(defs)\n"
                f["entry"]="import defs\noriginal=defs.incoming\nfrom join import Z\nprint('early',Z.field is original,Z.field is not defs.incoming,Z().field())\n"
        return f
    if kind in ("current","stale","published_alias","detached","other_current","negative_cold_code"):
        f["defs"]="""import state
phase=state.epoch
def incoming(self):
    return phase
if state.epoch==0:
    state.old=incoming
    state.epoch=1
    raise ValueError('retry')
"""
        # 两个不同来源位置有相同公开名；签发应区分唯一定义、实际对象与 generation。
        if kind=="other_current": f["other"]="phase=99\ndef incoming(self): return phase\n"
        e="""import state
try: import defs
except ValueError: print('failed')
import defs
print('old/new',state.old(None),defs.incoming(None),state.old is defs.incoming)
"""
        if kind=="stale":e+="defs.incoming=state.old\n"
        if kind=="published_alias":
            f["origin"]="from defs import incoming as f\nimport switch\nclass Root:\n    field=f\n"
            f["switch"]="import defs\ndefs.incoming=99\n"
        if kind=="other_current":e+="import other\ndefs.incoming=other.incoming\n"
        if kind=="detached":
            e+="""import importlib.util
fresh=importlib.util.module_from_spec(defs.__spec__)
defs.__spec__.loader.exec_module(fresh)
fresh.phase=31
print('outside',fresh.incoming(None),defs.incoming(None),fresh is not defs)
defs.incoming=fresh.incoming
"""
        if kind=="negative_cold_code":
            e+="""def unsigned(self): return 90
unsigned.__name__='incoming'
unsigned.__module__='defs'
defs.incoming=unsigned
"""
        f["entry"]=e+"from join import Z\nprint('value',Z().field(),Z.field is state.old)\n"
        return f
    raise ValueError(kind)

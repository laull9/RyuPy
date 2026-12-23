"""同一真实恢复资格下的普通函数：从首次失败到本代、旧别名和手动重执行。"""
CASES=("recovery_retried","recovery_clean","recovery_hidden_fresh","recovery_hidden_stale",
       "recovery_same_name","recovery_manual","recovery_old_alias","recovery_custom_builtins")

def graph(case, fixture):
    if case not in CASES:
        raise ValueError(case)
    files=fixture["graph"]("fresh_retry")
    # 两个原始失败样本按字节保持独立 v7.0 验收的内容，不人为加入 globals() 或显式逸出。
    state="phase="+("1" if case=="recovery_clean" else "0")+"\n"
    remember=""
    if case in ("recovery_hidden_stale","recovery_hidden_fresh"):
        state+="seen=[]\ndef remember(value): seen.append(value)\n"
        remember="    state.remember(incoming)\n"
    files["state"]=state
    files["defs"]="import state\n"+("__builtins__={}\n" if case=="recovery_custom_builtins" else "")+"phase=state.phase\ndef incoming(self): return phase\nif not state.phase:\n"+remember+"    state.phase=1\n    raise ValueError('first')\n"
    if case=="recovery_custom_builtins":
        # 不在被替换的字典中寻找异常名；该调用仍正常定义并返回 1，不能获得类域签发。
        files["state"]="phase=1\n"
    start="try: import defs\nexcept ValueError: print('first failed')\nimport defs\nprint('current',defs.incoming(None))\n"
    if remember:
        start+="import state\nprint('old/current',state.seen[0](None),defs.incoming(None),state.seen[0] is not defs.incoming)\n"
        if case.endswith("stale"):
            start+="defs.incoming=state.seen[0]\n"
    if case=="recovery_same_name":
        files["other"]="def incoming(self): return 99\n"
        start+="import other\nother.incoming.__module__='defs'\ndefs.incoming=other.incoming\nprint('decoy',defs.incoming(None))\n"
    if case=="recovery_manual":
        start+="old=defs.incoming\ndefs.__spec__.loader.exec_module(defs)\nprint('manual',old is not defs.incoming,old.__globals__ is defs.incoming.__globals__)\n"
    if case=="recovery_old_alias":
        files["origin"]="from defs import incoming as f\nimport alternate\nclass Root:\n    field=f\n"
        files["alternate"]="import defs\ndefs.__spec__.loader.exec_module(defs)\n"
        start+="original=defs.incoming\n"
    end=("from join import Z\nprint('alias',Z.field is original,Z.field is not defs.incoming,Z().field())\n"
         if case=="recovery_old_alias" else "from join import Z\nprint('bound',Z().field(),Z.field is defs.incoming)\n")
    files["entry"]=start+end
    return files

def accepts(case):
    return case in ("recovery_retried","recovery_clean","recovery_hidden_fresh","recovery_old_alias")

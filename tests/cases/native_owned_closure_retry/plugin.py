import ledger
version='old' if ledger.epoch==0 else 'new'
namespace=globals()
def root_value(): return version
def install(prefix):
    state={"count":0}
    def dispatch(event):
        state["count"]=state["count"]+1
        return version,prefix,event,state["count"]
    def peek():
        return prefix,state["count"],version
    def no_capture():
        return version
    return dispatch,peek,no_capture
first,peer,zero=install("orders")
if ledger.epoch==0:
    ledger.old=first
    ledger.peer=peer
    ledger.old_map=namespace
    ledger.old_zero=zero
    ledger.epoch=1
    raise ValueError("first")

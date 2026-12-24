import ledger
from functools import update_wrapper
version="staged" if ledger.epoch==0 else "active"
def canonical(event): return event
def register(prefix):
    state={"count":0}
    def dispatch(event):
        state["count"]=state["count"]+1
        return version,prefix,event,state["count"]
    return update_wrapper(dispatch,canonical)
callback=register("orders")
def expose(): return callback
namespace=globals()
if ledger.epoch==0:
    ledger.saved=callback
ledger.handshake()

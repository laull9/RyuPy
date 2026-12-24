import ledger
from functools import update_wrapper
marker="old" if ledger.generation==0 else "new"
def canonical(event): return event
def install(prefix):
    count=0
    def dispatch(event):
        nonlocal count
        count=count+1
        return marker,prefix,event,count
    def peek():
        return marker,prefix,count
    return update_wrapper(dispatch,canonical),peek
current,peer=install("orders")
if ledger.fail and ledger.generation==0:
    ledger.old=current
    ledger.old_peer=peer
    ledger.generation=1
    raise ValueError("first")

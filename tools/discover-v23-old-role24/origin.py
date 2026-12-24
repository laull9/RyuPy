import ledger
marker="old" if ledger.generation==0 else "new"
def make(kind,prefix):
    count=0
    if kind:
        def add(event):
            nonlocal count
            count=count+1
            return marker,prefix,event,count
        chosen=add
    else:
        def double(event):
            nonlocal count
            count=count+2
            return marker,prefix,event,count
        chosen=double
    return chosen
def open_ticket(kind,prefix):
    local=make(kind,prefix)
    return local
if ledger.fail and ledger.generation==0:
    ledger.old=open_ticket(True,"retained")
    ledger.generation=1
    raise ValueError("transient")

import ledger
def make():
    value=ledger.count
    def read():
        return value
    return read
read=make()
if ledger.count==0:
    ledger.saved=read
ledger.finish()

import ledger
label="old" if ledger.count==0 else "new"
def read():
    return label
ledger.finish()

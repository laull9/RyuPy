import ledger
stamp=8 if ledger.attempt==0 else 13
def serial():
    return stamp
import reader
if ledger.attempt==0:
    ledger.attempt=1
    raise RuntimeError()

def load():
    import producer
    return producer
try:
    load()
except ValueError:
    print("failed")
import ledger
try:
    new=load()
except NotImplementedError as error:
    print("refused",str(error)=="retry of a failed static module with unproven callable ownership requires independent execution state")
    print("count",ledger.count)
else:
    print("fresh",new.read(),ledger.count)

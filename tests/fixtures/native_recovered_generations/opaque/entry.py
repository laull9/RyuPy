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
    print("old",ledger.kept())
else:
    old=ledger.kept
    fresh=new.read
    print("functions",old is not fresh,old(),fresh())
    new.read=old
    new.label="now"
    print("reinstalled",new.read(),fresh())

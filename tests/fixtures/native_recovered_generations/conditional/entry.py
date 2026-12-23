try:
    import wrapper
except ValueError:
    print("failed")
import ledger
try:
    import wrapper as current
except NotImplementedError as error:
    print("refused",str(error)=="retry of a failed static module with unproven callable ownership requires independent execution state")
    print("kept",ledger.kept(),ledger.count)
else:
    new=current.producer
    old=ledger.kept
    fresh=new.read
    print("functions",old is not fresh,old(),fresh())
    new.read=old
    new.label="now"
    print("reinstalled",new.read(),fresh())

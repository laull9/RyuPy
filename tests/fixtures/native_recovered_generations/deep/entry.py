try:
    import wrapper
except ValueError:
    print("failed")
import ledger
import wrapper as current
new=current.producer.producer.producer
old=ledger.kept
fresh=new.read
print("functions",old is not fresh,old(),fresh())
new.read=old
new.label="now"
print("reinstalled",new.read(),fresh())

try:
    import producer
except ValueError:
    print("failed")
import ledger
import producer as new
old=ledger.kept
fresh=new.read
print("functions",old is not fresh,old(),fresh())
new.read=old
new.label="now"
print("reinstalled",new.read(),fresh())

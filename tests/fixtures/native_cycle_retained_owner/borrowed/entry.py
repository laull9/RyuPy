try:
    import origin
except ValueError:
    print("failed")
import witness
import origin
fresh=origin.get
print(witness.first is not origin,witness.reader is not fresh)
print(witness.first.label,origin.label,witness.reader(),fresh())
witness.first.label="retained"
print(witness.reader(),fresh())
origin.get=witness.reader
print("reinstalled",origin.get(),fresh(),witness.first.get is witness.reader)

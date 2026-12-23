values=(2,4)
def ordinary():
    return tuple(x+1 for x in values)
class Plain:
    item=4
print(ordinary(),Plain.item)

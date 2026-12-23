import numeric
class Cold:
    pass
class Hot:
    def __init__(self):
        self.x=0
    def increment(self):
        self.x=self.x+1
        return self.x
c=Cold()
m=vars(c)
m["x"]=9
h=Hot()
for n in range(4):
    h.increment()
print("typed",numeric.bump(41),h.x,c.x)

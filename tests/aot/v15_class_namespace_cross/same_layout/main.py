class Candidate:
    import math as calc
    source=(1,2)
    vals=tuple(value+1 for value in source)
    def __init__(self):
        self.value=5
obj=Candidate()
mapping=vars(obj)
mapping["value"]=8
print(Candidate.vals,obj.value,mapping is obj.__dict__)

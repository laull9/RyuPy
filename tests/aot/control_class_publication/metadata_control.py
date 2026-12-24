if True:
    class Candidate:
        def assign(self,x):
            self.x=x
item=Candidate()
item.assign(7)
print("metadata",vars(item),item.__dict__ is vars(item))

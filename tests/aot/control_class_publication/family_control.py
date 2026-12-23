class Root:
    def value(self):
        return 11
class Derived(Root):
    pass
if True:
    class Candidate:
        field=7
print("family",Derived().value(),Candidate.field)

def make():
    return 6
class Owner:
    value=make()
    @property
    def datum(self):
        return self.value
    @datum.setter
    def datum(self,v):
        self.value=v
a=Owner()
print(a.datum)
a.datum=10
print(a.datum,a.value)

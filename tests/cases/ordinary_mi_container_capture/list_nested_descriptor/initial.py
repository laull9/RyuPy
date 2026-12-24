class Token:
    def __init__(self):
        self.calls=0
    def __get__(self,instance,owner):
        self.calls+=1
        return "bound"
token=Token()
value=[token]

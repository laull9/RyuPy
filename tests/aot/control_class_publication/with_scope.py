class Keeper:
    def __enter__(self):
        print("enter")
        return self
    def __exit__(self, kind, value, trace):
        print("exit",kind is ValueError,str(value))
        return True
def fail():
    raise ValueError("stop")
with Keeper():
    class Suppressed:
        value=fail()
print("continued")
try:
    print("visible",Suppressed.__name__)
except NameError:
    print("unpublished")

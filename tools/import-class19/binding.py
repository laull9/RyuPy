from origin import dispatch
print("before", dispatch is None)
print("call", dispatch())
class dispatch:
    pass
print("after", type(dispatch()).__name__)

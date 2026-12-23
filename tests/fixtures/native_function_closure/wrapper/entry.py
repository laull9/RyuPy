from functools import update_wrapper
def original(x=3,*,y=4):
    "original doc"
    return x+y
original.note={"marker":7}
original.__wrapped__="fake"
def wrapper(x=1,*,y=2):
    return x*y
result=update_wrapper(wrapper,original)
print("wrapper",result is wrapper,wrapper.__wrapped__ is original,wrapper.__name__,wrapper.__doc__)
print("metadata",vars(wrapper) is wrapper.__dict__,wrapper.note is original.note,wrapper.__annotations__ is original.__annotations__)
print("calls",wrapper(),original())
vars(wrapper)["tag"]=9
print("live",wrapper.tag)
wrapper.__kwdefaults__["y"]=5
print("default",wrapper(),original())

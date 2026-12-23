try:
    class DirectSelf:
        value=DirectSelf
    print("self bound",DirectSelf.value is DirectSelf)
except NameError:
    print("class body unbound")
except (TypeError,AttributeError,NotImplementedError) as error:
    print("old",type(error).__name__,str(error))
try:
    print("after bound",DirectSelf.__name__)
except NameError:
    print("after unbound")

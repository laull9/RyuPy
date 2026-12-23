def plain():
    return 0
def factory():
    z="Z"
    a="A"
    def first():
        return z,a
    def second():
        return a
    def set_a(value):
        nonlocal a
        a=value
    return first,second,set_a
first,second,set_a=factory()
fresh,_,_=factory()
try:
    env=first.__closure__
    a,z=env
    shared=second.__closure__[0]
    print("identity",env is first.__closure__,a is shared,a is not fresh.__closure__[0])
    print("order",a.cell_contents,z.cell_contents,first())
    set_a("B")
    print("internal",a.cell_contents,second())
    shared.cell_contents="C"
    print("external",first(),second(),fresh())
    del a.cell_contents
    try:
        print(a.cell_contents)
    except ValueError as error:
        print("empty",str(error))
    try:
        second()
    except NameError:
        print("free-unbound")
    a.cell_contents="R"
    print("restore",first(),second())
except (AttributeError,NotImplementedError) as error:
    print("closure-unavailable",type(error).__name__)
try:
    first.__closure__=("fake",)
except AttributeError:
    print("readonly-set")
else:
    print("fake-set",first.__closure__==("fake",))
try:
    del first.__closure__
except AttributeError:
    print("readonly-delete")
except NotImplementedError:
    print("delete-unavailable")
try:
    print("plain",plain.__closure__ is None)
except (AttributeError,NotImplementedError):
    print("plain-unavailable")

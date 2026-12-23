def factory():
    def read():
        return value
    return read
    value=5
f=factory()
try:
    cell=f.__closure__[0]
    try:
        print(cell.cell_contents)
    except ValueError as e:
        print("empty",str(e))
    cell.cell_contents=19
    print("restore",f())
    del cell.cell_contents
    del cell.cell_contents
    try:
        f()
    except NameError:
        print("again-empty")
except (AttributeError,NotImplementedError):
    print("closure-unavailable")

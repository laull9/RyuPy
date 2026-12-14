def dispatch(x, /, y, *, z):
    return x, y, z

for op in (
    lambda: dispatch(1, 2, y=3),
    lambda: dispatch(1, unknown=True),
    lambda: dispatch(x=1, y=2, z=3),
    lambda: dispatch(1),
    lambda: dispatch(1, 2),
    lambda: dispatch(1, 2, 3),
):
    try:
        op()
    except TypeError as exc:
        print(str(exc))
    else:
        raise RuntimeError("expected TypeError")

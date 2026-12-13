def attempt(*args, **kwargs):
    try:
        print(int.from_bytes(*args, **kwargs))
    except TypeError as error:
        print(type(error).__name__, str(error))


attempt(b"\xff")
attempt(bytes=b"\xff", signed=True)
attempt(b"x", "big", True)
attempt(b"x", bad=1)

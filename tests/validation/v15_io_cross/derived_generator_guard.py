import io
class Native(io.TextIOWrapper):
    values=tuple(x for x in (1,2))
print(Native.values)

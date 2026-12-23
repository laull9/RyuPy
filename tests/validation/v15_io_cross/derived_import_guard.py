import io
class Native(io.TextIOWrapper):
    import codecs as local
print(Native.local)

# CP-only boundary; no native custom protocol or keyword claims.
class R:
    def __round__(self, *args):
        return args
class I:
    def __index__(self):
        return 2
for tag, f in [("custom-no", lambda: round(R())), ("custom-none", lambda: round(R(), None)), ("custom-index", lambda: round(1.234,I())), ("keywords", lambda: round(number=1.234,ndigits=2)), ("invalid-receiver", lambda: round("1.2"))]:
    try:
        print(tag,repr(f()))
    except Exception as e:
        print(tag,type(e).__name__,str(e))

if CASE == "path_unsupported":
    import os.path as p
    class Path:
        def __init__(self,value):
            self.value=value
        def __fspath__(self):
            print("called")
            return self.value
    for v in (b"a",Path(b"a"),Path(1),1,None):
        try:
            print("ok",p.splitdrive(v))
        except NotImplementedError:
            print("NI")
        except TypeError:
            print("TypeError")
    class Bad:
        def __fspath__(self):
            print("raises")
            raise ValueError("sentinel")
    try:
        p.splitdrive(Bad())
    except ValueError as e:
        print("ValueError",str(e))
elif CASE == "url_unsupported":
    import urllib.parse as p
    for s in ("İ:tail","ΟΣ:tail","Σ:tail","K:tail","中:tail","目录/İ:tail","İ","A:İΟΣ"):
        try:
            print(repr(s),p._splittype(s))
        except NotImplementedError:
            print(repr(s),"NI")
    for s in (b"A:x",1,None):
        try:
            print("ok",p._splittype(s))
        except TypeError:
            print("TypeError")

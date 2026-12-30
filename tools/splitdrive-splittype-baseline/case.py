if CASE == "posix_str":
    import os
    import os.path as p
    print("same",p is os.path)
    fn=p.splitdrive
    for s in ("","C:","C:foo","C:/x","//server/share","///a","//server//share","a\\b","a\x00b","目录/文件","/","a/","a:b:c"):
        print(repr(s),fn(s),type(fn(s)[0]).__name__,fn(s)[1] is s)
    class Path:
        def __fspath__(self):
            print("called")
            return "C:/x"
    print("pathlike",fn(Path()))
    print("direct",os.path.splitdrive("a"))
    print("keyword",fn(p="a"))
elif CASE == "posix_boundaries":
    import os.path as p
    fn=p.splitdrive
    class Path:
        def __init__(self,value):
            self.value=value
        def __fspath__(self):
            print("called")
            return self.value
    for value in (b"C:/b",b"a\x00b",Path(b"a"),Path(1),1,None):
        try:
            result=fn(value)
            print("ok",result,type(result[0]).__name__,type(result[1]).__name__)
        except TypeError as e:
            print("TypeError",str(e))
    class Bad:
        def __fspath__(self):
            print("raises")
            raise ValueError("sentinel")
    try:
        fn(Bad())
    except ValueError as e:
        print("ValueError",str(e))
    try:
        fn()
    except TypeError as e:
        print("missing",str(e))
    try:
        fn("a","b")
    except TypeError as e:
        print("extra",str(e))
elif CASE == "nt_oracle":
    import ntpath as p
    for s in ("","C:","c:foo","Z:/x","a:b:c","a\\b","//server/share","//server/share/a","//server","///a","//server//share","//?/UNC/server/share/a","//?/C:/x","//./device/x","//","/","a\x00b"):
        print(repr(s),p.splitdrive(s))
    for s in (b"C:/x",b"//server/share/a",b"//server",b"///a"):
        print(repr(s),p.splitdrive(s))
elif CASE == "url_ascii":
    import urllib.parse as p
    import urllib.parse as q
    print("same",p is q)
    fn=p._splittype
    for s in ("DATA:text/plain,hello","HTTP://a/b?c#d","a:","a:b:c",":no","/a:b","a/b:c","", "file.txt","1:two","a+b.c-d:tail","?A#:x"," A :b","A\nB:x\ny","A\r\tB:c","X\x00:b","ABC:目录","无斜线","目录/a:b"):
        print(repr(s),fn(s))
    print("direct",p._splittype("X:tail"))
    print("keyword",fn(url="X:tail"))
elif CASE == "url_boundaries":
    import urllib.parse as p
    fn=p._splittype
    for s in ("İ:tail","ΟΣ:tail","Σ:tail","K:tail","中:tail","目录/İ:tail","İ","A:İΟΣ"):
        print(repr(s),fn(s))
    for s in (b"A:x",1,None):
        try:
            print("ok",fn(s))
        except TypeError as e:
            print("TypeError",str(e))
    try:
        fn()
    except TypeError as e:
        print("missing",str(e))
    try:
        fn("x","y")
    except TypeError as e:
        print("extra",str(e))
elif CASE == "old_guards":
    import os
    import os.path as p
    import urllib.parse as u
    print("same",os.path is p)
    print("path",p.join("a","b",""),p.join("a","/b"),p.dirname("//a/b"),p.dirname("C:/a"),p.splitext("a/.x"))
    v=u.urlparse("HTTP://example.invalid/a;b?x#f")
    print("url",v.scheme,v.netloc,v.path,v.params,v.query,v.fragment)

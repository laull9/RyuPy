# One entry per case keeps distinct oracle results.
import posixpath as p
import os
if CASE == "identity":
    import posixpath as q
    import genericpath as g
    print("identity",p is q,p.__name__,g.__name__,os.path is p)
elif CASE == "lexical":
    for name in ("","foo","foo/","/","//","///","C:/a.txt","C:\\a.txt","a/.foo","a/...x","a/.x.txt","a/b.","a/b..","a//b/../","//a///b/..","a/../../b","../a.txt"):
        print(name,p.basename(name),p.dirname(name),p.split(name),p.splitext(name),p.splitdrive(name),p.normcase(name),p.isabs(name),p.normpath(name))
    print("join",p.join("a","b",""),p.join("a","/b","c"))
    print("common",p.commonpath(["a/b","a/c"]),p.commonprefix(["a/b","a/c"]))
elif CASE == "bytes":
    for name in (b"foo.txt",b"/x/.foo",b"//a/../b",b"C:\\a.txt"):
        print(p.split(name),p.splitext(name),p.splitdrive(name),p.normpath(name),p.join(name,b"c"))
    try:
        p.join(b"a","b")
    except TypeError as e:
        print(type(e).__name__,str(e))
elif CASE == "pathlike":
    class Custom:
        def __init__(self,value):
            self.value=value
        def __fspath__(self):
            return self.value
    print("str",p.splitext(Custom("a.txt")),p.join(Custom("a"),"b"))
    print("bytes",p.splitext(Custom(b"a.txt")),p.join(Custom(b"a"),b"b"))
elif CASE == "version":
    if hasattr(p,"splitroot"):
        for name in ("","a","/a","//a","///a"):
            print("splitroot",name,p.splitroot(name))
    else:
        print("no splitroot")
    if hasattr(p,"isjunction"):
        print("junction",p.isjunction("missing.file"))
    else:
        print("no isjunction")
    print("allow_missing",repr(p.ALLOW_MISSING),bool(p.ALLOW_MISSING))
elif CASE == "metadata":
    with open("sample.txt","w",encoding="utf-8") as f:
        f.write("hello")
    print("file",p.exists("sample.txt"),p.isfile("sample.txt"),p.isdir("sample.txt"),p.getsize("sample.txt"),p.samefile("sample.txt","./sample.txt"))
    print("missing",p.exists("not-present"),p.isfile("not-present"),p.isdir("not-present"))
    print("dir",p.exists("."),p.isdir("."),p.isfile("."))
    if hasattr(os,"symlink"):
        os.symlink("sample.txt","link.txt")
        print("link",p.lexists("link.txt"),p.islink("link.txt"),p.samefile("link.txt","sample.txt"),p.realpath("link.txt")==p.realpath("sample.txt"))
    else:
        print("no symlink")

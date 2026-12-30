if CASE == "shape":
    from pathlib import Path, PosixPath
    for text in ("", ".", "/", "//", "///", "//a/b", "///a//b", "a/./b", "a/../b", "../a", "a\\b", "中/é", "é/\u0301", "a/b/"):
        p=Path(text)
        print(repr(text),str(p),repr(p.anchor),p.parts,str(p.parent),p==PosixPath(text),type(p).__name__)
elif CASE == "lexical":
    from pathlib import Path
    for a,b in (("/a/b","/a"),("/a/b","/a/b"),("/a/bc","/a/b"),("/a/b","/a/bc"),("/a","/"),("/a","."),("a/b","a"),("a/b",""),("a/b","."),(".","."),(".",""),(".","a"),("a/../b","a"),("a/../b","a/.."),("a/../b","b"),("../a",".."),("../a","a"),("/a/../b","/a"),("//a/b","//a"),("//a/b","/a"),("///a/b","/a"),("//a","//"),("//a","/"),("/A/b","/a"),("中/é","中"),("中/e\u0301","中/é"),("a\\b/c","a\\b")):
        p=Path(a)
        for label,q in (("str",b),("path",Path(b))):
            try:
                print(a,b,label,p.is_relative_to(q))
            except Exception as e:
                print(a,b,label,type(e).__name__,str(e))
elif CASE == "cwd_independent":
    from pathlib import Path
    for a,b in (("missing-parent-xyz/not-created","missing-parent-xyz"),("missing-parent-xyz/../other","missing-parent-xyz"),("/missing-root-xyz/child","/missing-root-xyz")):
        p=Path(a)
        try:
            print(a,b,p.is_relative_to(b))
        except Exception as e:
            print(a,b,type(e).__name__,str(e))
elif CASE == "pathlike_errors":
    from pathlib import Path
    events=[]
    class F:
        def __init__(self,value):
            self.value=value
        def __fspath__(self):
            events.append("fspath")
            return self.value
    for label,arg in (("str",F("a")),("bytes",F(b"a")),("bad",F(1))):
        try:
            print("old-construct",label,str(Path(arg)))
        except Exception as e:
            print("old-construct",label,type(e).__name__,str(e))
    print("old-events",events)
    events.clear()
    p=Path("a/b")
    for label,arg in (("pathlike-str",F("a")),("pathlike-bytes",F(b"a")),("pathlike-bad",F(1)),("bytes",b"a"),("integer",1),("none",None)):
        try:
            print(label,p.is_relative_to(arg))
        except Exception as e:
            print(label,type(e).__name__,str(e))
    print("new-events",events)
    for label,call in (("noarg",lambda:p.is_relative_to()),("multi",lambda:p.is_relative_to("a","b")),("keyword",lambda:p.is_relative_to(other="a"))):
        try:
            print(label,call())
        except Exception as e:
            print(label,type(e).__name__,str(e))
elif CASE == "pure_boundary":
    import pathlib
    for name in ("PurePath","PurePosixPath"):
        try:
            cls=getattr(pathlib,name)
            p=cls("a/../b")
            print(name,type(p).__name__,repr(p.anchor),p.parts,p.is_relative_to("a"))
        except Exception as e:
            print(name,type(e).__name__,str(e))
elif CASE == "held_other_methods":
    from pathlib import Path
    p=Path("missing-parent-xyz/child")
    try:
        print("relative-to",str(p.relative_to("missing-parent-xyz")))
    except Exception as e:
        print("relative-to",type(e).__name__,str(e))
    try:
        print("parents",len(p.parents),str(p.parents[0]),str(p.parents[-1]))
    except Exception as e:
        print("parents",type(e).__name__,str(e))
    try:
        q=p.resolve()
        print("resolve",q.is_absolute(),q.name)
    except Exception as e:
        print("resolve",type(e).__name__,str(e))
    print("old",str(p),p.parts,p.is_absolute(),str(p.parent),str(p.joinpath("x")),p==Path("missing-parent-xyz/child"))

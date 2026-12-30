import mimetypes as m
print("module", m.__name__)
print("cold", m.inited)
if MODE == "deterministic":
    m.knownfiles = []
    m.init()
print("ready", m.inited)
for name in ("p.js","p.MJS","p.html","p.json","p.webp","p.svgz","p.tgz","p.tar.Z","p.tar.z","p.tar.GZ","p.unknown","p","https://example.invalid/p.jpg?x=1#f","https://example.invalid/p.jpg#f","data:,hello","data:text/plain;base64,QQ==","data:bad"):
    print("guess", name, m.guess_type(name),m.guess_type(name,False))
print("reverse",m.guess_all_extensions("IMAGE/JPEG"),m.guess_extension("IMAGE/JPEG"))
print("strict",m.guess_type("x.jpg",True),m.guess_type("x.jpg",False))
if MODE == "deterministic":
    m.add_type("application/x-ryupy-test",".rtest")
    m.add_type("application/x-ryupy-test",".rtest2")
    m.add_type("application/x-ryupy-test",".rtest")
    print("add",m.guess_type("a.RTEST"),m.guess_all_extensions("application/x-ryupy-test"),m.guess_extension("application/x-ryupy-test"))
    m.add_type("application/x-ryupy-common",".rcomm",False)
    print("common",m.guess_type("a.rcomm"),m.guess_type("a.rcomm",False))
    a=m.MimeTypes()
    b=m.MimeTypes()
    a.add_type("application/x-instance",".rtest")
    print("instances",a.guess_type("a.rtest"),b.guess_type("a.rtest"),m.guess_type("a.rtest"))
    print("map",m.types_map[".rtest"],m.common_types[".rcomm"],m.encodings_map[".gz"],m.suffix_map[".tgz"])
    p="fixture.types"
    print("read-before",m.read_mime_types(p)==None)
    with open(p,"w",encoding="utf-8") as f:
        f.write("# comment\napplication/x-foo rtest rnew # trailing\ntext/x-bar rtest\n")
    c=m.MimeTypes([p])
    print("file-instance",c.guess_type("a.rtest"),c.guess_type("a.rnew"))
    d=m.read_mime_types(p)
    print("read-file",d[".rtest"],d[".rnew"])
    print("read-missing",m.read_mime_types("does-not-exist.types")==None)
    m.init([p])
    print("warm-file",m.guess_type("a.rtest"),m.guess_type("a.rnew"))
    m.init([])
    print("warm-empty",m.guess_type("a.rtest"))
    m.init()
    print("reset",m.guess_type("a.rtest"))

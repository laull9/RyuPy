import sys
def b(value): return list(value.encode("utf-8"))
def position(stream):
    try: return stream.tell()
    except (OSError, ValueError) as error: return type(error).__name__
def fixture(name,encoding,nl):
    with open(name,encoding=encoding,newline=nl) as f:
        print(name,encoding,repr(nl))
        print("zero",b(f.read(0)),"first",b(f.read(1)))
        cookie=f.tell()
        a=f.read(2)
        f.seek(cookie)
        same=f.read(2)
        print("cookie-roundtrip",b(a),b(same),a==same)
        f.seek(0)
        for n in [0,1,2,3,5,-1]:
            print("line",n,b(f.readline(n)))
        print("tail",b(f.read()))
        f.seek(0)
        print("iter",[b(line) for line in f])
        f.seek(0)
        print("hint",[b(line) for line in f.readlines(3)],b(f.read()))
mode=sys.argv[1]
newlines={"valid-null":None,"valid-empty":"","valid-lf":"\n","valid-cr":"\r","valid-crlf":"\r\n"}
if mode in newlines:
    for path,encoding in [("utf8.txt","utf-8"),("ascii.txt","ascii"),("latin.txt","latin-1")]:
        fixture(path,encoding,newlines[mode])
elif mode=="linear-cookie":
    for path,encoding in [("clean-utf8.txt","utf-8"),("clean-ascii.txt","ascii"),("clean-latin.txt","latin-1")]:
        with open(path,encoding=encoding,newline="\n") as f:
            print(path)
            for n in [0,1,1,2,2,-1,1]:
                print(b(f.read(n)),f.tell())
            f.seek(0)
            print(b(f.read(1)),f.tell())
            cookie=f.tell()
            print(b(f.read(2)),f.tell())
            f.seek(cookie)
            print(b(f.read(2)),f.tell())
else:
    for path,encoding in [("bad-leading.bin","utf-8"),("bad-continuation.bin","utf-8"),("bad-scalar.bin","utf-8"),("bad-truncated.bin","utf-8"),("bad-overlong.bin","utf-8"),("bad-surrogate-cr.bin","utf-8"),("bad-ascii.bin","ascii")]:
        with open(path,encoding=encoding) as f:
            if mode=="malformed-type":
                try:
                    f.read()
                    print(path,"unexpected success")
                except UnicodeDecodeError as error:
                    print(path,type(error).__name__)
            else:
                print(path,"zero",b(f.read(0)),position(f))
                try: print("first",b(f.read(1)),position(f))
                except UnicodeDecodeError as error: print("first-error",type(error).__name__,position(f))
                try: print("rest",b(f.read()),position(f))
                except UnicodeDecodeError as error: print("rest-error",type(error).__name__,position(f))
                f.seek(0)
                try: print("retry",b(f.read()),position(f))
                except UnicodeDecodeError as error: print("retry-error",type(error).__name__,position(f))

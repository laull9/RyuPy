# Intentional reference mismatch: file/gzip byte results and refusals, not a pass.
import io
import gzip


def run(label, opener, filename, encoding, errors):
    try:
        f = opener(filename, "wt", encoding=encoding, errors=errors)
    except NotImplementedError:
        print(label, encoding, errors, "unavailable")
        return
    print(label, encoding, errors)
    pair = chr(0xd83d) + chr(0xde00)
    for text in ("😀", chr(0xd800), chr(0xdc80), pair, "A😀" + pair + "B", "é", "\n"):
        try:
            n = f.write(text)
            print("ok", n)
        except UnicodeEncodeError as error:
            args = error.args
            if len(args) == 5:
                print("error", args[0], args[1] is text, args[2], args[3], args[4])
            else:
                print("missing", len(args), str(error))
    f.close()
    f = opener(filename, "rb")
    print("raw", f.read().hex())
    f.close()


for label, opener, filename in (("file", io.open, "one.txt"), ("gzip", gzip.open, "two.gz")):
    for errors in ("strict", "surrogatepass", "surrogateescape", "replace", "ignore"):
        run(label, opener, filename, "utf-8", errors)
    for encoding in ("ascii", "latin-1"):
        run(label, opener, filename, encoding, "strict")

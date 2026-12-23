# Only exact strings and strict UTF-8. No claim about mutable exception attributes.
import gzip
import io


def exercise(label, opener, filename, newline, eol):
    f = opener(filename, "wt", encoding="utf-8", errors="strict", newline=newline)
    write = f.write
    print(label, write("A😀\n"))
    pair = chr(0xd83d) + chr(0xde00)
    for bad in (chr(0xd800), chr(0xdc80), pair, pair + "😀" + pair):
        value = "😀\n" + bad + "X\n" + pair
        expected = "😀" + eol + bad + "X" + eol + pair
        try:
            write(value)
        except UnicodeEncodeError as error:
            args = error.args
            print(args[0], args[1] is value, args[1] == expected, len(args[1]),
                  args[2], args[3], args[4], str(error))
    try:
        f.writelines(("kept", "😀" + chr(0xd800) + "😀", "lost"))
    except UnicodeEncodeError as error:
        print(str(error), error.args[2], error.args[3])
    print(write("!"))
    f.close()
    reader = opener(filename, "rb")
    print(reader.read().hex())
    reader.close()


for label, opener, name in (("disk", io.open, "one.txt"), ("gzip", gzip.open, "two.gz")):
    for newline, eol in ((None, "\n"), ("", "\n"), ("\n", "\n"), ("\r", "\r"), ("\r\n", "\r\n")):
        exercise(label, opener, name, newline, eol)

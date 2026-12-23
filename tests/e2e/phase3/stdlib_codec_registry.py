# 公开有限原生codec registry，不执行外部编码器。更完整的跨CP/物理门见tests/validation。
import codecs
utf = codecs.lookup("UTF-8")
other = codecs.lookup("utf8")
print(utf.name, utf is codecs.lookup("utf 8"), utf is other, utf == other)
print(codecs.encode("字", "utf8"), codecs.decode(b"\xc4\xdf", "latin-1"))
print(utf.decode(b"\xe4", "replace"))
print(codecs.lookup("ascii").encode("a"))
try:
    codecs.lookup("ryupy-unknown-encoding")
except LookupError as error:
    print(str(error))

"""原生当前拒绝，不计为CP等价；已知未实现编码不能伪作未知 LookupError 或另一个codec。"""
import codecs
for name in ("utf-8-sig", "utf-16", "cp1252", "rot13"):
    try:
        codecs.lookup(name)
    except NotImplementedError:
        print(name, "known unsupported")
    else:
        raise AssertionError("unsupported codec escaped")
try:
    codecs.register(lambda name: None)
except (AttributeError, NotImplementedError):
    print("dynamic registry unavailable")
else:
    raise AssertionError("uncertified dynamic search escaped")
print("BOM", codecs.BOM_UTF8.hex())

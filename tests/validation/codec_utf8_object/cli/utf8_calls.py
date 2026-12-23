# 原生正例：四元组槽位、真实动态方法、缓存键、错误状态、二进制流和可变实例字段。
import codecs
import io

info = codecs.lookup("utf-8")
other = codecs.lookup("utf8")
print("type", type(info) is codecs.CodecInfo, isinstance(info, tuple), len(info), info.name)
print("slots", info[0] is info.encode, info[1] is info.decode, info[2] is info.streamreader, info[-1] is info.streamwriter)
for key in ("utf-8", "UTF 8", "utf_8", "u8", "utf", "utf8", "utf8_ucs2", "utf8.ucs2", "utf8_ucs4", "cp65001", "utf八8"):
    entry = codecs.lookup(key)
    print(key, entry is info, entry is other, entry == info, entry.encode is info.encode,
          entry is codecs.lookup("!!" + key + "!!!"))
print("dotted aliases distinct", codecs.lookup("utf8.ucs2") is not codecs.lookup("utf8_ucs2"))
saved = info.encode
data, used = saved("𝄞字")
value, count = info.decode(input=data, errors="strict")
print("roundtrip", data.hex(), used, value, count)
encoder = info.incrementalencoder()
decoder = info.incrementaldecoder()
print("incremental", type(encoder) is info.incrementalencoder, type(decoder) is info.incrementaldecoder,
      encoder.encode(value, True) == data, decoder.decode(b"\xe4") == "")
state = decoder.getstate()
try:
    decoder.decode(b"A", True)
except UnicodeDecodeError as err:
    print("bad", str(err), state == decoder.getstate())
decoder.reset()
decoder.setstate(state)
print("restored", state[0].hex(), decoder.decode(b"\xb8\xad", True))
stream = io.BytesIO()
writer = info[3](stream)
reader = info[2](stream)
writer.write(value)
reader.seek(0)
print("stream", reader.stream is stream, writer.stream is stream, stream.getvalue().hex(), reader.read(1), reader.read())
info.name = "temporary"
info.encode = "shadow"
print("mutated", codecs.lookup("utf_8").name, other.name, info.encode, saved is info[0], info[0](value)[0] == data)
info.encode = saved
info.name = "utf-8"

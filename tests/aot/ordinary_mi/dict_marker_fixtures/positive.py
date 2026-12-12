import toml
from toml.decoder import InlineTableDict, TomlDecoder

class Bucket(dict):
    pass

def inspect_table(root, base):
    item = root["data"]
    cls = type(item)
    print(type(root) is base, isinstance(item, base), isinstance(item, InlineTableDict))
    print(cls.__bases__[0] is base, cls.__bases__[1] is InlineTableDict, cls.__base__ is base)
    print(cls.__mro__[1] is base, cls.__mro__[-2] is InlineTableDict, cls.__mro__[-1] is object)
    print(item["x"], item["y"], item["y"] == 3)
    item["z"] = 5
    print(item["z"], len(item))

inspect_table(toml.loads("data = {x = 1, y = 3}"), dict)
inspect_table(toml.loads("data = {x = 2, y = 3}", _dict=Bucket), Bucket)
decoder = TomlDecoder()
first = decoder.get_empty_inline_table()
second = decoder.get_empty_inline_table()
print(type(first) is type(second), isinstance(first, InlineTableDict))
decoder._dict = Bucket
changed = decoder.get_empty_inline_table()
print(type(changed).__bases__[0] is Bucket, isinstance(first, Bucket))

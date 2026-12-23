# 明确负控：绝不按公开方法/名称授权任意流或模拟close副作用。
import codecs
calls = []
class Pretender:
    def close(self):
        calls.append("unexpected")
for name in ("utf8","ascii","latin1"):
    codec = codecs.lookup(name)
    for factory in (codec.streamreader, codec.streamwriter):
        try:
            factory(Pretender())
        except NotImplementedError:
            print(name, "uncertified stream refused", calls)
        else:
            raise AssertionError("arbitrary stream received authority")
assert not calls

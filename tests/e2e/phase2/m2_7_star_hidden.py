# 非协议隐藏类保留真实类身份，但不参与隐式公开键重导出。
import fixtures.star_hidden.beacon as beacon
import fixtures.star_hidden.relay as relay
from fixtures.star_hidden.relay import *

print(value, obj.read(), factory() is beacon.__resource__, hasattr(relay, "__resource__"))
beacon.__local_note__ = "hidden"
from fixtures.star_hidden.beacon import *
print(beacon.__local_note__, obj is beacon.obj, factory() is beacon.__resource__)

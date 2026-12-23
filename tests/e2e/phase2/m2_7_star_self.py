# 同名自导入不能替换已有值，真实子模块须在初始化成功后才挂接。
from fixtures.star_self import *
print("after", before is sub.key, key is before, marker is key.marker, value is before.value)
import fixtures.star_self as owner
print("same", owner.key is key, owner.before is before)
print("cached", initial is again, cached is sub.cached, owner.cached is cached)
try:
    from fixtures.star_self.failed import token
except ValueError:
    print("kept", owner.failed is failed, failed is sub.failed)

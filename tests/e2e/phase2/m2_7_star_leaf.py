# 一次真实模块初始化；重复导入活读，旧绑定是原对象，不是模块槽的引用。
items = 99
_private = "old"
from fixtures.star_leaf.plain import *
import fixtures.star_leaf.plain as source
print(_private, items is source.items, double(4), hasattr(source, "_private"))
old = items
source.items = [7]
from fixtures.star_leaf.plain import *
print(old, items, old is items, items is source.items)
from fixtures.star_leaf.named import *
print(_selected, items, unwanted)
from fixtures.star_leaf import consumer
print(consumer.call(), hasattr(consumer, "_private"))
# 有序写前缀：来源初始化时捕获目标；缺第二个属性后第一项保留、第三项未写。
try:
    import fixtures.star_leaf.failing
except AttributeError:
    from fixtures.star_leaf import broken
    print(broken.failing.first, broken.failing.last, broken.failing.first is broken.first)
# 空导出仍初始化，已有目标值不能被覆盖。
ignored = "kept"
from fixtures.star_leaf.empty import *
print(ignored)

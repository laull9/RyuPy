# 已初始化普通模块可多层重导出。导入为当次对象快照，不是别名槽。
from fixtures.star_chain.outer import *
import fixtures.star_chain.outer as source
import fixtures.star_chain.middle as middle
print(before, after, named, plain, selected, shared, held, middle.shared)
print(hasattr(source, "_selected"), hasattr(middle, "_selected"), hasattr(middle, "_unlisted"))
saved = shared
source.shared = ["new"]
from fixtures.star_chain.outer import *
print(saved, shared, shared is source.shared, held is middle.held)

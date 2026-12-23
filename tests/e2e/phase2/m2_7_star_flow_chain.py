# 普通源码重导出保留首次发布次序与当前值，不能借静态名单掩盖实际分支。
from fixtures.star_flow_chain.outer import *
from fixtures.star_flow_chain import leaf, outer

print(before, token, leaf.token, box, after is box, outer.box is leaf.box)
outer.box = [21]
from fixtures.star_flow_chain.outer import *
print(box, after, leaf.box)

# 两条正常控制流具有相同首次公开键顺序；真实分支和私有全局仍照常执行。
from fixtures.star_flow.branch import *
import fixtures.star_flow.branch as source

print(count, payload, report(), Item is source.Item)
saved = payload
source.payload = [11]
from fixtures.star_flow.branch import *
print(saved, payload, payload is source.payload, report())

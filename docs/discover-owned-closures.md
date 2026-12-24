# 实验：发现返回函数的真实普通模块所有者

`--native run --discover-owned-closures ENTRY.py`，或原生 AOT/OneFile 加完整
`--resources`；不混用手选 Instance、直接 globals 或其它自动/外来来源计划。
默认路径不运行该冷分析。

此选项仅在同根实际硬普通源码闭图中，以真实 HIR 函数/局部/模块槽身份分析
有限无循环的 NestedDef、局部别名、正常分支合并及跨模块稳定显式导入。
只有实际入口中已证同一来源返回函数的 `__globals__` 读取形成需求；
单独 `__closure__` 不迁移原 Legacy。未知参数转发、两种模块来源的合并、
重绑公开def/导入槽、任意视图逃逸、callable字典写、包、星号、类及其它未知
形态均不签发新来源。没有独立证明则不选择。第一层至多选择一个真实来源。

最终按同一个真实 FileId/来源指针重新分析 Instance HIR 的实际定义发布槽及
return/分支叶子，与预览真实定义位置匹配；不复用预览数字ID，不把消费推导
写入运行时权限。资源及最终 UnitMeta、MIR真实 State/Env/code 与原生 owned-cell
收据仍由既有显式层验证。旧失败代保存的函数不作为需求推断，真实对象调用时
只读取自己的 owner；未知静态函数或 descriptor 不因本选项获得新权限。

In graphs with eager module annotations, do not select a discovered owner. The
annotation expression may execute arbitrary side effects, including from another
source. Retain the ordinary actual file-role lowering and old Legacy path; this
profile does not grant an annotation or star-flow source/receiving slot.

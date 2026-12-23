# 显式普通实例星号，不改变默认模块计划

`cargo build -p ryupy-cli --features native-ordinary-star` 后，使用
`ryupy --native --experimental-ordinary-star --instance-module 目标 --instance-module 来源 run main.py`。
目录 AOT 使用相同参数与 `build main.py --aot --resources resources.json`。只认本次图里的两个
普通根文件、对应绝对导入的真实语法范围、唯一实例登记及初始化上下文。不得借用包、provider、
候选、类、导入回边或嵌套/循环站点；无权从包名、静态导出名单或模块公开字段推断端点。

源的名单是运行时值，绝不预发布。这里的编译门比传输层窄，不准调用、类或其它导入，只接
模块体直属星号或直属 try 的正文星号。测试一在已缓存源、失败目标重试时更换名单；测试二
在不预热源的另一布局观察晚到非法键之前确实写入的私名、已改公开键及尚未覆盖的尾部。
未选择试点时仍使用原有 Legacy 与包实例计划，不补齐第三方包、不声称全项目或性能提升。

`ordinary_pair_gate.py CLI CP39 CP312 [--aot]` 用两个 CPython 实时比对原生 JIT 和可选的 Linux
目录 AOT。AOT 模式检查 ILC 响应文件、删除源码/构建目录、搬迁发布目录及 glibc 的实际加载记录。

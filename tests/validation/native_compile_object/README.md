# 原生 compile/exec 代码对象（实验）

`--features native-compile-units` 独立开启，默认关闭。固定源码、固定文件名和 "exec" 模式才会用同一 Ruff/HIR/MIR/CIL 流水线预编译；
运行期先求出真实调用目标。真实 compile 产生带独立常量所有者的代码对象，绝不执行正文。只有 exec 消费该对象才用提供的 globals/locals 执行。
替代 callable 获得原值；同一代码对象可以反复执行且复用常量，不共享命名空间。字符串 exec 仍每次创建新的代码常量所有者。

支持有限来源元数据 co_name/co_filename，未知结构比较、哈希、任意代码对象修改、字节码、任意运行期文本/模式、隐式命名空间均不在本切。
不等价于支持字符串生成器的实时编译或整个第三方包。默认、provider、trace、__future__ 禁止发布未登记的代码执行能力。

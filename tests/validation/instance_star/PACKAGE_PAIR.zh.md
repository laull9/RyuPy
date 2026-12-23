# 显式的包接收方与普通子模块

用 `cargo build --locked -p ryupy-cli --features native-ordinary-star` 编译 CLI，再用
`ryupy --native --experimental-package-star uno.exports run entry.py` 明确选取同一源根中的
一个普通子模块与它的直接父包。按源位置识别父包顶层唯一的相对星号语句，不按包名匹配；
未提供标记时不扩大默认覆盖。其他权限（普通命名 fromlist、子包挂接、全局变量）仍来自各自的证明。

子模块可以隐式导出，或用真实的 list/tuple 作为 `__all__`。按索引读取，再立即写入父包的实际字典，
中途异常不回滚之前的写入。重试使用新的父包实例和仍在缓存中的已完成子模块。类、循环、非受管端点、
方向不符、注册代码或状态被调换均不在试点内。没有对第三方源码作适配或改写。

运行 `python tests/validation/instance_star/package_pair_gate.py CLI CP39 CP312 --onefile`：
两个固定程序先验证默认拒绝，再比较两个 CPython、显式 JIT 以及分别构建的单文件应用。
移动时只保留各自的启动器，删除源和构建目录，不允许加载 CPython 或 CoreCLR。

# ADR-0250：有限虚数字面量候选

Ruff 已解析的 Complex 节点保存两个精确 binary64 分量。有限分量进入独立 HIR Literal，
非有限仍保留原 E0100。类型与模块槽保守使用 Dynamic；trace 能力域将该值视为未知，
不认领额外 primitive、权限或运行合同。

MIR 使用两个既有 boxed F64 和固定的 DynBuiltin complex 规范构造入口；不解析 Python
源码中的 complex 名字，不新增 MIR 常量类型、运行时 ABI 或 provider 权限。负号仍通过
既有动态一元协议执行，保留实部和虚部的零符号；后续运算及其失败沿现有有限 PyComplex 合同。
不扩大非有限、溢出、字符串转换、用户转换、复数幂、格式/反射或常量对象池化边界。
More-itertools 原源码中的虚数记号只提供通用语法证据；本候选不能视为项目兼容，双 CP、
JIT、原生搬迁及旧控制待验收。

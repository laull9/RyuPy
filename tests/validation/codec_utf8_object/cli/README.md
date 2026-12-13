# 冻结树隔离试验，非公开 API

仅由 codec-utf8-private.yml 从 e166a7c437337a67540524d6396263625aca379e
复制 A 和 B。A 不允许暴露 lookup、CodecInfo 或 register，且在原始
Click 8.1.7 入口必须复现 _compat:52。只在 B 的无 Git 临时归档启用
已锁定运行时树的私有查找对象和既有声明试验，分别检查叠层前后摘要。

原始 Click 后验保留严格行号门，独立检查还要求原版入口 JIT 和搬迁后
OneFile 与 CP 输出完全相同。即使入口一致也不代表完整生命周期或默认支持。
另外分别比较 UTF-8 正例与明确排除项：CPython 3.9.25/3.12.13 的成功、
未知 LookupError、真实搜索回调与私有 B 的明确拒绝按两套预期检查。
B 拒绝 646、Latin-1、带 BOM 的 UTF-8 和未知项，未提供搜索注册；
不能把这些结果计作 CPython 兼容。独立 click_streams.py 仅验证实际
CPython 上编码切换与搜索回调，不声称 B 流已兼容。

工作流保留诊断输出，不发布私有 CLI 或打包产物，也不改变默认项目门。

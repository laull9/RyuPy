# TZif 原方法验证（不是整包、OneFile 或 AOT）

仅在独立归档上以 Linux JIT 运行，**不修改仓库产品或默认授权**。按同一 commit 及其树校验三条路径。所有 .txt 均为 git apply 输入；base/pre/trial.sha 覆盖涉及的源码，sha256 约束验证器、补丁与清单。每个投影的 CLI 均单独构建并校验内嵌运行库，拒绝重复应用。不会用 RYUPY_RUNTIME_DIR 替换产物。运行阶段删测试源码、变更路径、清空 PATH，禁用 Python 路径。验证 CIL 入口、JIT 核心库及 glibc 动态加载记录无 libpython；这不是通用全进程审计或跨平台证明。

- stock: 原版在中性叶文件 :342 拒绝。pre: 应用已隔离的静态元类、类读取、签名叶异常匹配、单索引推导、词法来源与整数解包能力，原始 :328 槽声明仍拒绝。trial: 额外签发直接静态列表声明的有限布局。
- 真实 CP 包：校验 python-dateutil 2.9.0.post0、six 1.16.0/1.17.0 轮子和 America/New_York TZif 资源。CP 3.9.25 有 listcomp 帧；3.12.13 内联。托管实现必需有唯一 CIL 来源，不等价于暴露 Python 帧。
- 中性 parcel.leaf 只保留原字节 328–385、488–710、1817–1828 和行号，用 Reader 作壳。对照两版 CP；核对 236 个索引的对象身份、六行时区记录、UTC/本地序列校验和、错误路径和 CIL 的 15 个叶函数入口。完整包仍拒绝；本实验未包含独立的下标删除与私名投影。
- struct 是窄接口：标准大小、显式字节序的 bBhHiIlLqQ、x 填充与重复，连续缓冲区。零长度格式特例。对照原 gzip 头解析。未实现默认 ABI 对齐、浮点和字符串；无 pack/unpack_from；切片步长非一由 memoryview 拒绝。surface 与 rejections 只验证差异明确，不计入 CP 等价。没有将 Python struct.py 委托给外部解释器。
- 布局来自签名普通 ModuleFile 的直接类声明，保留实际声明列表；修改元素、追加或重绑不会改变已建布局。重复、私名、间接或未签名声明即使 CP 接受也必须拒绝，不等于通用 __slots__ 支持。

# v16 严格单体准入负证审计（仅实验）

固定 d581c7ca9a462d395468c0f80effa7d8572b6319 / tree b7059e6ebbcd73fd5639970efbca91ba6120a08a。原产品不改。保完整实际 standalone 树，绝不删除现资产。

## 全局可达边

PySystem.InitializeState 无条件引用 InstallSqliteResolver；RegisterBase/Register 的共同 RegisterPrefix 无条件登记 sqlite3，PySqlite.CreateAttributes 固定连接构建委托。RegisterSuffix 无条件公开 os/pathlib/importlib/resources/metadata/util 等原生能力。ADR-0222 的 NativeModuleRequirements 只冻结 inspect，旧动态/未知路径保完整。于是「本次源码未 import SQLite」「DT_NEEDED 没 SQLite」「单次运行未访问」都不能断言 runtime 静态闭包无该加载。静态 provider 选取须由编译后真实模块权威、完整导入边、反射/别名/动态模块/外部消费者、C ABI provider/runtime 等约束共同证明，未知保持原能力。真实入口副作用/异常与所有既有模块身份保留，不按第三方名称裁。未来新 profile 须从一般 feature selection 通用闭图开始，先证明只选择可达注册及真正无未知授权的 narrow domain，再让 runtime/ILC 实际根闭合；动态和 unknown 保完整或明确拒绝 strict 模式。不可通过删动态库或静态猜测绕过。

## 受限真实验证

两独立自然原固定入口 SortedContainers2.4.0、Tomli2.0.1，原始输入/锁 sdist 不改；对照实际原动态导入+inspect fixture（经 wrapper 原样 import，并读取外部 argv 指定非机密文件）、原固定 Pyfiglet1.0.2 字体资源及 SQLite portable seed。外部用户输入文件合法，证明路径消费与分发声明是不同问题，不能静态单靠 open 一律禁止应用 IO。该 control 对未经证明文件来源的 strict profile 应拒绝而非把用户输入误收集进包。

实际固定 SDK 收集本次 ILC response 与实际 output object 路径、定义/重定位符号、最终真实 ELF 配对 .dbg Build ID/debuglink CRC、对应实际 runtime DLL 来源、SDK restore project.assets.json 与本次对应包 SHA512/nuspec repo/archived native 成员/所选 target native；只保存有限匹配符号计数与例子、摘要和公开包元数据，非整个 link graph 或完整动态闭包证明。以确证新增的 runtime 原生符号根为结论，不以无符号推出未实现或可删。实际完整树 exact-set/文件SHA 独立验签（非生产普通空 SHA 字段）；真实全许可、原字体与实际 SQLite 动态库保留。删除自己输入和构建/原路径并搬整个目录，双CP字节、退出、stderr、单真实 loader 无libpython/CoreCLR，SQLite独立CP读取生成数据库且实际绝对internal native init。非速度或RSS。全部 strict single 拒绝并精确列已观测阻塞，即使该业务 direct native 运行正确。只读官方实际还原 NuGet 包的目录/manifest/SDK target 证据是来源锁定，不等同发行给其它 RID 的静态 archive 验证；若缺官方 same-RID 静态产物/初始化 ABI/授权闭包，继续当前动态模式，不新引其他 provider。

## 静态 SQLite 后续

当前 pin Microsoft.Data.Sqlite10.0.15 和 SQLitePCLRaw.bundle_e_sqlite3 2.1.13，runtime 统一 props。需要首先从实际官方 upstream commit 与 NuGet 资产验证归档来源和构建选项。只有同 RID 严格可核的静态 .a/.lib、符号和 NativeAOT 调用接口（已存在通用 binding 真实 NativeLibrary+精确 DirectPInvoke；SQLite 官方 provider 的初始化是另一个合同）、SQLitePCL provider 初始化完整生命周期、无动态 fallback、功能/异常/事务/锁/数据库跨CP读写以及许可证原文可访问交付的真门同时通过，才可能缩小该已知 blocker。Linux x64 静态结果不能外推 macOS arm64/Windows x64，ABI差别和 CRT/system ABI 分开。协议若不能证，留原布局。不修改生产默认 manifest scope，完整许可证不能默默丢。已有 standalone 和 OneFile 继续分别验收。

## 续轮范围

前两次真构建的测试工具错误保留：51485413122 timeout位置参数误用；51486142556 错比NuGet content与整个ZIP hash。官方 NuGet.Client `PackageArchiveReader` blob 1fb7fba0… 与 `PackageExtractor` c7c173ba… 明确区分 signed content与 whole archive。续轮仅复证一项Sorted真实链接根，先独立保存 actual link receipts；SDK真实 PackageArchiveReader.GetContentHash 与 project.assets / .nupkg.metadata.contentHash 比，whole ZIP 与 .nupkg.sha512 比，另记录 .signature.p7s存在，不冒充签名认证。原Tomli/动态文件反射/Pyfiglet/SQLite进一步链接根控制未执行，不宣称已通过；此前目录立项实物验收不重复。

# 直接 NativeAOT 交付与严格单体准入（设计草案）

基线 d581c7ca9a462d395468c0f80effa7d8572b6319 / tree b7059e6ebbcd73fd5639970efbca91ba6120a08a。本草案不修改产品、公有 CLI、默认发布形态或任何资产。不承诺速度、内存、静态完全闭包或所有平台。本轮测试只是现有 standalone 的实际资格；不把 test-only 载体当发布。

## 结论与取舍

**当前已有直启、不自解包的规范应用模式**，优先采用：
```sh
ryupy --native main.py --mode standalone
# 或 --standalone；默认输出父目录 ./dist
# 目标机分发整个 dist/main.dist，直接运行其中 main（Windows: main.exe）
```
`--native` 越过默认自动 provider 选择，是原生执行域选择而非单文件/依赖裁剪。若业务需要经授权的 CPython 内部接口，保留原已有 provider 入口和完整闭包；禁止把兼容执行冒充纯 CIL。既有布局名称 **internal/**（不是 _internal/），不改名。根只有真实 NativeAOT 入口和 internal；内部包含布局 marker、manifest、资源、原生库、配置及许可证，调试文件如实际 SDK 生成亦保留。发放完整目录，目标机从任意 cwd 运行，无额外壳、无强制解包。普通默认仍是 OneFile；它适合必须交付一个文件而且允许临时解包的需求。macOS .app 模式另有现行合同。

- 直接目录：不额外压缩/封装，内层真正业务进程直接运行；相同目录的资源可被业务进程读写，多个进程共享由用户管理的持久路径。这与 OneFile 每次私有解包资源隔离本来就不同，不能以启动快路悄悄置换。
- OneFile：真实 v16 Linux 51481171498 在两个原样项目与 SQLite 边界，每次逻辑成功写 35,954,721 / 41,863,297 / 34,651,336 B；普通自有子进程 strace 真证完整每文件独占写、两个并发独立根及清理。对应完整目录直接运行无该提取根。逻辑调用返回字节不是物理磁盘吞吐、耗时或 RSS。原始固定 Pyfiglet 样例不能冒充全字体 gallery 通过。
- 严格单体：实际一个 executable，启动时没有内嵌解包壳；可有目标平台声明的系统 ABI（如 Linux glibc/loader），不等同全静态 libc 或跨系统。仅用户显式选择、同次证明闭包才成立。当前 **没有证明或实现**。空/无外部数据声明、一次 bare inner 可运行、一次 trace 没有访问某资产、甚至 DT_NEEDED 无某库，都不是准入证明。

## 精确源证据

1. args.rs 应用入口 Mode::Standalone 与 --standalone 已存在；默认 Onefile，默认非 --native 选择 auto provider。aot.rs:322–526 先冻结 ResourcePlan，在独占 host 运行真实 dotnet publish --self-contained true，再挂载资源/provider/绑定；静态 binding 已用实际冻结 archive + 精确 DirectPInvoke 符号 + NativeLibrary，动态 binding 则必需侧文件。同次实际 SDK 版本、managed input 元数据、真实 publish 树枚举及 native image 验证均已有。普通 SHA 字段按 ADR-0182 为空，隔离测试另从实际 SDK 输入计算 SHA。ILC 输入引用只能证明输入，不是保留闭包。
2. application_layout.rs canonicalize 保留 native 入口，将本轮拥有的 _internal 或其它依赖移入 internal；严格 marker、角色与 manifest 路径映射。application_native_relocate.rs 只按真实已搬移文件及原有序 RPATH/LC 边改写 ELF/Mach-O，保留未知/系统边，macOS 必须保实际签名授权。Windows 无同一改写，不能以 Linux 证据声称 PE 所有加载边已闭。
3. PyApplicationSqliteResolver.cs 对 canonical 固定 RID SQLite 路径使用绝对 NativeLibrary.Load，失败直接传播、不回退 cwd/PATH；已有宿主 resolver 保持优先。PyApplicationLayout.cs 与 PyModuleLocations.cs 只从 AppContext/实际 NativeAOT processPath 定位；marker 五字段、4096 字节、非链接、拒重复/未知/坏值，映射旧 _internal 逻辑 ABI 到 internal 相对子树；无 marker 原平铺合同仍存在。PyModuleResourceLocations.cs 只接受实际注册包位置；PyResourcePathContext.cs as_file(Path) 返回原对象，不创建临时副本；因此替换为虚拟路径会改变 __file__/open/as_file/写入语义。不要以全局字符串替换重新路由用户原路径。
4. manifest.rs:176–187 schema1 真实 scope dynamic_dependency_closure_complete=false、native_retention_proven=false；资源扩展另报 declared_resources_complete 只覆盖声明域。manifest_files.rs 记录普通文件/角色/大小和打开前后元数据一致性，普通 SHA 字段按 ADR-0182 留空、非普通拒绝；本独立测试才计算真实 SHA；unclassified_sidecar 不等于可删。ADR-0046 明确非认证/无完整竞态沙箱；ADR-0239 已接受规范布局；ADR-0052 owner/history/回滚继续生效。不要把已有 manifest 的缺省 false 改成 true 来通过资格。
5. RuntimeDependencies.props 固定 Microsoft.Data.Sqlite10.0.15/SQLitePCLRaw.bundle_e_sqlite3 2.1.13，与真实许可 ThirdPartyNotices.sqlite3.txt 共发行；runtime.rs 按固定合同选择宿主 RID 库、许可及托管资产，不按扩展推断可删。PySqlite.CreateAttributes 只建字典，首次连接加载 native。实际 51481171498 三内层 DT_NEEDED 均只有 libm.so.6/libc.so.6/ld-linux-x86-64.so.2，但 SQLite 真动态加载/mmap libe_sqlite3.so；无库 bare scratch seed 退出23；Pyfiglet bare 缺真实字体退出1；Sorted bare 仅此次58B CP 输出成功。上述全部保留。
6. 已有 opt-in `--onefile-symbols detached` Linux glibc x64 只通过真实同一 ELF Build ID、debuglink CRC、原清单及私有全套恢复验证移出一个 SDK .dbg，而且保完整符号 kit；4 原消费者 51479410698 实测分发壳文件约减43–46%，**总归档体积增加**，并不改变自解包，也不删除许可证或资源。其校验可复用于未来独立 native symbols 方案，但当前 CLI 仅允许显式 OneFile，不假装支持 standalone；Mac/Win .dSYM/PDB 配对须另证。

## 最小可实施下一切：报告资格，不裁资产

无需新增同义命令或第二层 launcher；在 docs/README CLI 选择说明增加上述现有入口。单独构建期或现有发布审计工具新增版本化 **deployment assessment**（待设计，非当前 schema），输出有界纯数据并保原 manifest schema 不变，可另输出到非交付树，不改入口/marker/manifest。以下字段语义示例，值不是实测报告：

```json
{
  "schema_version": 1,
  "mode": "standalone",
  "launch": "direct_native",
  "self_extracting": false,
  "artifact_manifest_identity": "sha256:<actual digest>",
  "target_rid": "linux-x64",
  "runtime_profile": "native",
  "entry": "main",
  "dependency_root": "internal",
  "single_executable": "not_proven",
  "static_loader_inventory_complete": false,
  "runtime_dynamic_closure_complete": false,
  "resource_closure_complete": false,
  "license_delivery_complete": false,
  "unknown_policy": "retain",
  "blockers": ["runtime_native_dependency", "unclassified_sidecar"]
}
```

报告 entry 和全部资产须从实际已验证 manifest、marker、真实文件/像格式及对应 SDK 取值。若 opt-in 需要强摘要身份，仅对明确开启的独立审计生成，保默认 ADR-0182 的普通 hash 空字段与构建成本约束。记录每条明确边、所属源机制、目标逻辑路径、RIDs/系统 ABI 声明及未解析原因；分类角色不是可达性证明。区分编译源身份/已生成引用、SDK 最终真实 link maps、动态加载授权、声明数据、实际分发文件。只输出相对名和摘要，不采集绝对宿主路径、环境变量值、不新增运行时扫描；信任边界与现有清单相同。不支持/未知均保留；报告不得通过一次运行将未知标成 absent，也不得默默省略未分类资产。可直接统计 inventory 字节，不猜压缩贡献或性能。

未来如果选择 strict single 模式：
- 先独立批准可信 same-RID 静态 SQLite archive（来源版本/许可证/符号/ABI/编译选项及 provider 初始化所有权），真实 direct PInvoke/NativeLibrary/linker evidence；绝不删当前共享库来伪造 static。若合法授权/技术无法证明，拒绝 strict single；可继续当前 standalone。其它 C ABI 绑定沿同样原则；任意 dllimport/dlopen/ctypes/动态扩展/外部 provider 未闭合均阻挡。声明系统 ABI 精确允许列表须可验证，不用宿主机器任意库名填充缺项。
- 完整静态模块图及最终 ILC/链接根检查分别成立；实际选项无已声明额外资源/数据/locale/provider/source payload，或每个可嵌数据有明确可证明、保 Python 可观察合同的实现。涉及真实路径、可写资源、source-reflection、未解析动态导入/API、native sidecar、未知依赖或相对文件路径未证明则拒绝。不能只扫描 AST 或 import 名，需所有别名/注册/动态入口覆盖；初版宁可全部不准入。不要靠减少 Python 支持域/包名白名单冒充广泛兼容。
- 调试信息需有可恢复、明确同次配对的交付策略；许可证/必需 NOTICE 从原受信发布全部保留，若要在可执行中嵌入须按具体许可条件验证实际可访问获取方式，未经核验继续 sidecar。报告自身不能为 strict single 的副文件，构建/audit/symbol kit 保在独立构建归档，不等于公开单文件。
- 构建完成后的 exact set 只有入口，验证真实 ELF/PE/Mach-O、位宽、SDK/RID、系统 ABI、链接 & 受授权动态根；运行证据还需在干净目标机器移除全部输入、空环境、不同 cwd/Unicode 空格路径、真实业务多路径、异常、信号、退出码。通过后仅声明**本次实际构建及其明确合同**，不推广到该包所有代码或其他 OS。任何产物发生变化都要重新证明；未通过明确拒绝，保留完整已发布目录及回滚/owner/history、不假装 fallback 成单体。

## 资格门与负例

本轮 test-only gate 固定两原始项目 SortedContainers2.4.0/Pyfiglet1.0.2 和仓内原 SQLite portable.py seed，实际公开 --native <entry> --mode standalone，固定原 sdist SHA 和双 CP3.9.25/3.12.13，固定 v16 源/Sdk/实际 runtime DLL 与 ILC response。清单与根 exact set、所有 SHA/大小、SQLite 库和许可、Pyfiglet 原真实字体 SHA及逻辑到真实 internal 路径、scope false；搬整个完整目录，删除输入与构建树，两次直接运行、空环境+自己的 TMPDIR、只一个 native loader、无 CPython/CoreCLR、SQLite 独立 CP 打开生成数据。旧的已验 own-child strace 负责提取行为，不重复追踪；TMPDIR 退出为空本身不是未发生写入证明。只保留有限测试结果/路径摘要，不发布二进制。Linux x64 先验；其他平台证据需分别建立。原门 51482992401/job159099900864 Sorted 真完整通过，Pyfiglet 构建成功但来源字体路径测试将 str 误作 Path，未完成其搬迁；续门只执行未完成 Pyfiglet/SQLite，不重做 Sorted，不掩盖原失败。

下一切的资格报告先用两个不同真实布局复验标记/role、未分类 sidecar、资源/locale、SQLite 延迟加载、原 provider 的对照；更改摘要、缺资源/许可、错误架构、未知动态边/同名库、坏/重复 marker、绝对/父级/链接/大小写碰撞、多运行、部分失败和已有 owned 成功产品保持不变等负控。明确记录拒绝发生于哪一阶段、不获成功产物；测试负控只用自己独占临时目录，不删除真实用户文件或 fallback。若今后实现真正 strict single，普通目录/OneFile、原固定项目和一般静态/动态 ABI 另外 full make check 与三真实平台原生迁移均需通过。

## 不优先共享缓存

共享 cache 不是满足「不强制自解包」的最短路径；首运行仍需要解包，缓存会留下额外副本，且用户每次自解包的私有可写资源语义不能改变。用户能分发完整目录时优先直接布局。若明确必须单文件且接受缓存，另立 opt-in：可信压缩 payload 内容身份 + 目标 RID/provider/layout；受保护的用户根及全部父链 no-follow/同一文件系统 identity，禁止混用同名/旧内容；独占 staging、CreateNew 原子 no-replace 发布、完成标记与强摘要一致校验；并发锁和真实进程租约含跨 exec/子进程延迟加载，崩溃残留需可证明无活跃租约，不以时间/rename/unlink 推断；非启动路径有界 GC/磁盘预算。默认可写隔离需每次私有克隆，只有真 reflink/COW 及属性/权限/文件系统 proof 才可快路，失败用真实完整私有 copy 或明确拒绝，不 hardlink 给可写应用。共享只读方案需显式承诺变更资源写语义。Windows ACL/Junction/share 锁、macOS 代码签名/沙箱、Linux symlink/mount/TOCTOU 各独立真负例与并发/中断验证。复杂度高，尚无产品；不因缓存省逻辑写入猜速度或物理 I/O。

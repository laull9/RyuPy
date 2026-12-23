# 独立提案：显式锁定纯 wheel 资源快照

首切仅 Linux glibc x64 的显式 `--native build --aot/--onefile --wheel-resources lock.json`，无默认变更。JSON schema 1：

```json
{"schema_version":1,"wheel":"package.whl","sha256":"<64 lowercase hex>","packages":[{"anchor":"package.resources","roots":["."]}]}
```

一个用户选择的 wheel，外部 SHA256 是 archive 身份，RECORD 只做完整性校验。anchor 是同源普通包；roots 是包内目录路径或 "."，不允许重叠，不按数据扩展名选中。普通 Python 源由已审核 archive 内存字节进入真实源码闭图；其它搜索根遮蔽同名包拒绝。用户授权的根下非代码文件进入既有 ResourcePlan，限 256 anchor / 1024 resource / 16 MiB / 64 MiB，不自动扩大到其它发行包、安装环境、setup、wheel data 安装映射或原生组件。已编译源码不会变成资源，.pyi 不部署。

压缩快照 ≤16 MiB、解压总量 ≤64 MiB、普通 ZIP32 单卷，无扩展头/注释/descriptor/加密、完整不重叠 local/central/EOCD、逐项 CRC/RECORD/哈希，portable 路径与碰撞拒绝。使用 rawzip 0.5.3（MIT, Rust1.85, 禁止 unsafe）+ 锁内 flate2 + csv/base64；不执行安装钩子、不联网。输入和此轮私有快照经逐层 nofollow 目录句柄与普通文件身份，源/资源冻结及发布读取复核原 archive 内容；外层仍遵循既有 AOT owned attempt / 用户可信非并发输出根合同，不能宣传沙箱或任意敌对同 UID 文件系统保证。其它 OS 与不合格式的 wheel 保持现有显式 --resources 合同，不退回盲搜。历史 attempt 及诊断按原有所有权保留。此入口不搬运发行元数据或代替发布者处理许可证声明；需单独核对分发义务。

只认可声明资源的搬迁验证，不声称整个 wheel 的全语义兼容、所有 ZIP 变种、或动态导入覆盖。

## Schema2 多 wheel 同次输入（同一 Linux opt-in 合同）

既有 schema1 单轮的结构、来源与报告形状保留。schema2 使用：

```json
{"schema_version":2,"wheels":[{"wheel":"first.whl","sha256":"<64 lowercase hex>","packages":[{"anchor":"first.data","roots":["."]}]},{"wheel":"second.whl","sha256":"<64 lowercase hex>","packages":[{"anchor":"second","roots":["data"]}]}]}
```

最多8轮；聚合压缩64MiB、解压64MiB、ZIP条目4096、资源锚256/资源1024，单轮仍保留首切上限。外部哈希与实际 wheel 路径必须唯一，每轮普通顶级包名称在全图大小写互斥。ZIP读取和逐文件解压前以剩余总预算为界；所有锁来源审核完成才建立同一个独占私有快照，每个真实硬源码必须由其唯一顶级根绑定的 archive 提供，拒绝入口根同名/大小写遮蔽，不依赖其他搜索位置。只把被授权的资源根下字节和源码通过既有资源/源码复核部署；未选数据不落地。schema2的私有报告记录各 wheel SHA256、所属顶级包、锚点及聚合计数。无默认行为或 Windows/macOS 授权变化。

## macOS arm64 POSIX 受限 opt-in

扩展为真实 macOS arm64（不含未验证 Intel Mac）与既有 Linux glibc x64 同源合同。Windows 及其它未验证目标仍明确拒绝。macOS 的目录/文件身份来自同一 POSIX openat 父链和普通活句柄；输入路径需指定真实物理路径（若用户选择的 /var、/tmp 等别名为符号链接，则明确拒绝，不作自动 canonicalize）。Darwin 的设备号类型按 MetadataExt 表示复核，不使用词法路径/长度/时间代替设备与inode身份。输出仍仅使用原有 owned attempt 契约；没有隐式跟随用户输入符号链接、安装或默认打包扩大。

## 独立候选：schema3 明示分发元数据与入口组

既有 lock schema1/2 不变；schema3 为显式可信 wheel 输入，普通 AOT/JIT 的目录分发快照 schema1 保留。例如：

```json
{"schema_version":3,"wheels":[{"wheel":"first.whl","sha256":"<64 lowercase hex>","top_level":"first","packages":[],"metadata":{"entry_point_groups":["example.plugins"]}},{"wheel":"second.whl","sha256":"<64 lowercase hex>","top_level":"second","packages":[{"anchor":"second","roots":["data"]}],"metadata":{"entry_point_groups":[]}}]}
```

每轮显式普通顶级包，packages 可空仅用于明示 metadata；省略 metadata 仍只授权非空资源声明。至少一轮声明 metadata。仍只有 macOS arm64 / Linux glibc x64，AOT/OneFile，不能用于 JIT 或 Windows。完整已核 archive 字节内提取唯一 dist-info/RECORD 根，所有轮的 METADATA Name/Version 为无折行无重复的普通头且与根身份一致、归一化分发身份唯一；完全保留获授权分发的元数据和逐文件 SHA256，复用原全快照 1MiB/2048 文件/4MiB载荷上限，未授权分发不进入载荷。不读安装环境，不执行安装或入口点，不自动扩大资源。

新的 embedded closed_snapshot schema2 为每分发附明示 entry_point_groups，保留未知组和原值可发现，未选组即使目标已编译也拒绝 EntryPoint.load。选组必须真实存在且非空，每轮选组至多64、聚合新增硬模块最多256，ASCII INI 与无extras的普通点分目标首切；每个目标模块必须属于同一真实锁轮的唯一普通包/文件，所有父包齐全且无歧义。真实编译硬源码从同一内存 archive 的对应路径进入，拒绝遮蔽。载荷保留动态 EntryPoint.load 属性链和普通 import_module 可重绑定语义，不把它变成静态调用或运行时沙箱。不存在的模块构建时硬拒绝，动态缺属性按运行时真实失败；入口编译不等于执行。普通闭快照 schema1 的既有发现/加载和默认行为不变。原生 metadata 当前仅此 entry_points 合同，不声称 version/metadata/read_text 等未实现 API。优先验收原版不同数据/插件组合、原CP3.9/3.12字节流、搬迁目录与孤立OneFile及失败/旧产物保护。

本轮独占 attempt 另记录 wheel-verified-sources.json 的 hard_graph_verified 阶段，保存经过实际解析硬源码校验的模块名、已审核 archive 内路径和实际编译文本 SHA256；候选预先声明的目标与真实硬源码回执不得混为一谈。该阶段不单独证明代码已成功发射，产物清单仍核实际发射模块。仅 schema3 写该回执。

### 可信元数据与认证编译器目录的组合候选

显式硬图原先关闭整个默认 AOT 来源计划，造成真实原版 Markdown 的已部署目录产品无法完成 find_spec 对认证标准库源码的查询。此候选仅在默认 CatalogOnly 策略且锁轮 schema3 有显式元数据时复用既有编译器自带源码目录与真实 AOT 模块位置；不打开普通来源候选、宿主环境或自动分发扫描，不补齐用户缺失模块或覆盖其同名父包。用户/锁轮来源仍只经原硬图和 archive 字节权限；所有候选必须持真实 catalog 令牌（模块名/种类/位置/同一原字节），独立回执列出其 SHA256 和 hard 状态，实际发射另核清单。不改变 schema1/2、ExplicitOnly 策略、普通默认编译和无真实源码元数据的原 find_spec 拒绝；不造 spec 或按第三方名特化。候选应由真实搬迁原业务与独立 catalog/legacy 失败控制验收。

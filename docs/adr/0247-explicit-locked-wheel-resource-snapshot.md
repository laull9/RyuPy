# 独立提案：显式锁定纯 wheel 资源快照

首切仅 Linux glibc x64 的显式 `--native build --aot/--onefile --wheel-resources lock.json`，无默认变更。JSON schema 1：

```json
{"schema_version":1,"wheel":"package.whl","sha256":"<64 lowercase hex>","packages":[{"anchor":"package.resources","roots":["."]}]}
```

一个用户选择的 wheel，外部 SHA256 是 archive 身份，RECORD 只做完整性校验。anchor 是同源普通包；roots 是包内目录路径或 "."，不允许重叠，不按数据扩展名选中。普通 Python 源由已审核 archive 内存字节进入真实源码闭图；其它搜索根遮蔽同名包拒绝。用户授权的根下非代码文件进入既有 ResourcePlan，限 256 anchor / 1024 resource / 16 MiB / 64 MiB，不自动扩大到其它发行包、安装环境、setup、wheel data 安装映射或原生组件。已编译源码不会变成资源，.pyi 不部署。

压缩快照 ≤16 MiB、解压总量 ≤64 MiB、普通 ZIP32 单卷，无扩展头/注释/descriptor/加密、完整不重叠 local/central/EOCD、逐项 CRC/RECORD/哈希，portable 路径与碰撞拒绝。使用 rawzip 0.5.3（MIT, Rust1.85, 禁止 unsafe）+ 锁内 flate2 + csv/base64；不执行安装钩子、不联网。输入和此轮私有快照经逐层 nofollow 目录句柄与普通文件身份，源/资源冻结及发布读取复核原 archive 内容；外层仍遵循既有 AOT owned attempt / 用户可信非并发输出根合同，不能宣传沙箱或任意敌对同 UID 文件系统保证。其它 OS 与不合格式的 wheel 保持现有显式 --resources 合同，不退回盲搜。历史 attempt 及诊断按原有所有权保留。此入口不搬运发行元数据或代替发布者处理许可证声明；需单独核对分发义务。

只认可声明资源的搬迁验证，不声称整个 wheel 的全语义兼容、所有 ZIP 变种、或动态导入覆盖。

# Linux x64 双管道专用宿主门（仅试验）

- 只通过 `.github/workflows/native-process-pipes.yml`，在同一 SHA 的临时 detached worktree 应用 `overlay.py`。校验 21 个原文件 SHA 及替换结果，另放入 6 个源文件与一个 cfg(test) 发射单测；不改普通 CLI、主工作树、OneFile 或兼容率分母。禁止用生产构建直接调用此实验。第一次运行须以实际结果为准。
- 只检验 CPython 3.12.13 UTF-8 常见输入与原生连续字节。另用新进程运行 CP 3.9.25 对照：8190 + 6 文本后写二进制标记，输出同长而顺序不同。两种候选进程逐字节对齐的是 3.12.13；断管的退出刷新仅要求 120 与诊断各自精确固定，不把 Runtime 的 96 B 与 CP 的 129 B 当作相等。每形态 3 条严格匹配（raw、boundary、broken）、1 条部分相符（final）、8 条拒绝，另测不同入口程序集调用。
- 编译前拒绝非 linux-x64、已指定 provider 的图和项目原 trace 证书；旧入口与新入口在同一次单测内分别序列化。检查 Main 的第 4 / 21 条直接 MemberRef、Runtime 1.0.0.0、签名和异常区间；以旧 Guest、错误方法名及不同程序集做反证。独立 JIT apphost 要有真实映射，独立 NativeAOT 要有准确 Guest / Runtime / 宿主 PE 和 ILC 响应，搬迁后分别执行。不宣称删源、防篡改或完整 Python 支持。
- 信任根为隔离监督进程、固定工具链和生成宿主。每个构建临时凭据只经额外控制管道送达；宿主自行持有 fd 1/2，Runtime 只借用，拒绝非阻塞、非匿名管道或捕获后的宿主 writer 替换。该协议仅服务测试，不防同 UID 恶意代码，不能凭当前 Console 识别更早的替换。故正式通用 JIT、嵌入与 AOT 宿主均不签发。AOT 与 JIT 运行前的进程映射仅为预发放快照，不是全生命周期执行归属审计。
- 可选 Markdown 只在主门成功后另做 JIT。原版 3.5.2 三十三个 Python 文件与入口均验摘要，ASCII / Latin-1 同一份 UTF-8 输入独立比较。结果单列，即便失败也不替代或改变主门。不得以此宣称原包、任意编码、TTY、Windows、非严格 UTF-8、原生 fd 关闭时序或性能达标。

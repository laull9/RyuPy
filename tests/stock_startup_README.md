# Linux x64 Stock CIL 启动拆分（非默认）

仅在 `wip/real-project-aot-20261212` 显式以 `[profile:startup] ` 开头并触碰工作流列出的文件时运行原版 48 次校验。
该组为普通 Release，无局部归约 feature；PBS 3.12.13/20260807、SDK 10.0.403、原版 luhn 0.2.0 和调用代码与
[旧归约诊断](https://github.com/laull9/RyuPy/actions/runs/49095718295) 的 CP 输出逐字相同，不复用旧包大小、时钟或结论。
只测一组时 4 次官方构建、2 个私壳；`all` 仅另行手动选择（含可变别名和重绑定控制，12 次官方构建）。
若 GitHub 尚未从默认分支登记该工作流，使用相同固定环境和干净 WIP 检出，按工作流先准备 PBS、设置
`GITHUB_SHA` 并在仓库外指定尚不存在的结果目录，手动运行：
`"$py" -B tests/profile_stock_startup.py target/release/ryupy "$dist" "$RUNNER_TEMP/startup" all`。
不修改原 20 项、已有门槛、CLI 默认值或分发策略。

## 身份与体积

* 真实目录、OneFile 各自独立构建 A（默认）与 B（仅增加 `--strip-libpython-debug`），固定默认 Brotli。
  这是显式 GNU objcopy --strip-debug，不是 split debug、`--onefile-symbols detached` 或去掉动态符号。
  原件须保留以供调试，正式签名应在打包之后。CLI 原本就在重定位前核验 ELF 映射。
* 对每个真实产物检查 NativeAOT、provider、实际文件、搬迁后映射及无源码约束；逐项大小和本轮 SHA 见
  `files.json`，不上传二进制或符号。动态导出的名称/类型/绑定/可见性、非 libpython 运行载荷指纹与归一
  provider 必须一致。SDK 主体及 .dbg、产物清单、独立链接与实测大小分别记录，不假设二进制同一。
  主体包含运行时和业务，不能由 ELF 整体推算单独业务代码。两份库的 .debug_* 和 .rela.debug_* 记在
  单独桶，剩余含节表、填充等，故不能把调试节总和等同于裁剪后净差。
* 真实缺桥负例仅对测完的临时目录运行并复位；必需符号缺失和资源截断、重复由核验器及两套壳解析测试拒绝。
  独立观察的动态归属仍不完整。不是启动期零 Python 或完整部署认证。

## 时间

* 官方时钟只含 CP/A/B 普通发布物，无诊断变量。每组预热后做两遍全排列、12 个新进程三联；
  每次用同一个 CP 预言核对退出、两条输出流与文件。是热文件缓存整进程时间，不是冷机或驻留吞吐。
* 另跑 S（实际单文件）、I（私壳关探针）、T（同私壳开探针及 RYUPY_STATS），
  每臂的完整压缩资源在 S 与 I/T 壳内均恰好出现一次。私壳只能解释自身路径；
  比较 T/I 及 S/I 原始行判定扰动，不能把分项当作 S 的实测时间。诊断组 slots 对应 S→cp、I→A、T→B，
  这些只是共享漂移判定器槽位，不是 CP 解释器或裁剪开关。任一组超过对称 10% 门则全部撤回汇总比。
* 仅 T 有分项。逐行 parts_ns 之和必须等于 process_ns；extract_ns 与 child_ns 是重叠小计，勿重复相加。
  解包包含 Brotli、资源读取、写入、目录/权限/开关文件和剩余验证；外壳启动及结束见 outside_shell。
  child_ns 从 Process.Start 返回到 WaitForExit 返回。main_through_shutdown 从 RunMain 到退出回调，
  包含业务及关停，不等于纯吞吐。其余包含加载、初始化、退出及观测，不能冒充精确动态加载器时间。
  单次中位数不保证可加。任一失败、未跑、漂移或跨不同实验都不出优化结论。

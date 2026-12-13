# Linux OneFile：单独保留原生调试套件

仅 Linux glibc x64。应用入口必须显式选 `--onefile` 或 `--mode onefile`；
不支持旧 `build`、隐式默认模式或已有发布名。未指定 `--onefile-symbols detached`
时不改布局、压缩档位、符号或覆盖规则。

```sh
ryupy app.py --onefile --onefile-symbols detached -o '构建 01'
# 可另加 --onefile-compression balanced；只需要原生编译时可另加 --native
cp '构建 01/app.detached/onefile/app' ./app
```

**只分发最后这个可执行文件**。将 `构建 01/app.detached/symbols` 整个目录私下归档，
不要上传构建树、套件或整个输出父目录。原生调试信息可含本机源码路径和符号名称。
套件保存内层程序完整 ELF 及原名 .dbg、固定入口 Program.cs、原清单、实际嵌入清单、
pair.json（schema 2、SDK、入口、移出记录、GNU Build ID / debuglink / CRC、
Main 符号与示例地址）。没有另行收集项目源码、第三方组件或外壳的调试文件。

```sh
cd '构建 01/app.detached/symbols'
addr2line -f -e image/app "$(python3 -c 'import json;print(json.load(open("pair.json"))["elf"]["address"])')"
```

示例应解析到该次 SDK 宿主 Main 和 Program.cs:1，不是任意 Python 行号。
调试原生崩溃时选同一版本的套件和**内层**地址（动态加载时需换算加载基址）。
解包目录没有自动同目录符号查找；需要该行为时请保留默认方式。

## 边界与失败

仅在同一轮 SDK native、publish、完整交付树的入口和符号逐字相同，且宿主模板、
原始清单角色、SDK、ELF64 x64、两端 Build ID、debuglink 名及 CRC、调试节与 Main
符号均匹配时，才从归档副本中去掉这一个 SDK 文件及其清单记录。不是按 .dbg
后缀过滤。CRC 不是认证；请使用可信工具链和自己控制的输出目录。

完整链接输入、构建树和 .dist 保留于 `.ryupy-symbols-*.build` 私有目录。
需预留额外磁盘，过程中还会创建完整副本及伴随套件。入口 ELF 和 .dbg 各限
512 MiB，核验时会同时占用内存。外壳发布后复验套件，仅通过同文件系统
renameat2(RENAME_NOREPLACE) 整体提交到新目录。已存在的文件、目录、断链、
另一进程抢占或文件系统不支持均拒绝，不自动删除或替换。失败或中断可留下
私有工作目录；复查后可自行清理。重试请使用新的输出父目录。
这是进程可见性的原子提交，不承诺断电后持久化。

## 验收

`tests/general_projects/onnx_cpu/symbols/transaction.py <ryupy>` 测真实 CLI、
中文搬迁、离线恢复、异常、冲突、错误配对和发布中断。
`onnx-onefile-detached.yml` 对比 B（真实显式选项 + balanced）
与 A（同一轮完整内层重封的标准 balanced 外壳）。对照复核各自压缩流在对应外壳中
唯一逐字匹配，不假定独立 SDK 构建的外壳本身相同。交付大小不含私有套件；
热文件缓存下的新进程时间不代表冷盘启动或推理吞吐。仅存统计报告，不上传套件。

## 如何选择压缩档位

需要缩小 Linux 分发文件且能另外保存配套符号时，可组合
`--onefile --onefile-compression balanced --onefile-symbols detached`。
[原版 records 同一 ELF 的 28 轮对照](https://github.com/laull9/RyuPy/actions/runs/49049738005)
中，以完整符号的标准压缩重封产物为对照，实际 CLI 组合把发给用户的文件从
17.25 MB 减到 8.61 MB，进程启动到退出的配对中位耗时少约 34 ms。主要收益
来自移出 SDK 符号；单改压缩档位的耗时差较小。该次另存的私有符号套件约
32.4 MB，不计入分发体积。它不是总存储减半，也不代表其他应用、冷盘启动或吞吐。
在这组测试里，首字节是在程序完成一段工作后输出的，不是解包就绪时刻。
这组报告的峰值内存字段受采样进程影响，不用于比较各方案的内存。
[独立校准后的同一原始负载实测](https://github.com/laull9/RyuPy/actions/runs/49055190136)中，
CPython 约 27.4 MiB，裸 NativeAOT 和两种单文件布局均约 65 MiB（12 组中位数）。
外置符号减少分发大小，此处未测到可区分的运行峰值改善。口径为进程或已等待子进程
中的最高驻留量，不是多个进程同时占用的内存之和。

## 离线归档核验（schema 2）

该选项单独在 pair.json 的 sha256 下记录五个完整文件：image（内层 ELF）、
debug（原名 .dbg）、onefile（外壳）、original 和 embedded（原始及嵌入清单）。
只在显式套件构建时计算，普通发布、普通清单及运行时解包不变。先保留来自可信发布的
pair.json（例如单独受保护或签名的归档），恢复前核对每个文件的完整 SHA-256。
Build ID 用于找到候选，不能验全文件；不可信方若能改写同目录的 pair.json，
目录内的摘要也不能认证来源。外壳完成前不生成最终 pair.json，发布点仍为整体无覆盖提交。

Linux ONNX 验收另外在一次搬迁的单文件暂停期间，针对已解出的内层 ELF 做
GDB batch 离线文件加载。只在测试临时目录硬链接 .build-id/xx/rest.debug，
对照空目录、不同构建符号、正确构建符号。禁用自动脚本和远端符号下载；
不附加任何进程，不检查实时调用栈，也不额外交付符号副本。

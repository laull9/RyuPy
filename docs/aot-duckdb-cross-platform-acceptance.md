# DuckDB 报表 NativeAOT 三平台搬迁验收

2026-12-12，受测源码 `b6c226d5f0b73b6221976c17f65d1b5b1868e2bc`，.NET SDK 10.0.403，Rust 1.99.1，CPython 3.9.25。使用 DuckDB 1.4.4、Jinja2 3.1.6、MarkupSafe 3.0.3 的真实 wheel。两份业务模块编译为 CIL，第三方依赖由随包 CPython 执行。

| 系统 | 目录 NativeAOT | 单文件 NativeAOT |
| --- | --- | --- |
| Ubuntu 24.04，Linux x64 | 通过 | 通过 |
| Windows Server 2022，Windows x64 | 通过 | 通过 |
| macOS 15，arm64 | 通过 | 通过 |

[CI 48976861510](https://github.com/laull9/RyuPy/actions/runs/48976861510) 以同次 CPython 为基准：删除临时构建输入后，把产物搬到新路径，隔离 PATH 和 Python 环境；50,003 条合成记录的只读 SQL 与 HTML 输出逐字节相同。按真实运行报告检查 Python 依赖模块来源；目录版移除 DuckDB 扩展后应失败；单文件核查退出后的临时解包清理。

Windows 随包的是来自 VS 2022 的微软签名 `msvcp140.dll`（14.44.35211.0），核对冻结字节和注册搜索目录。初次验收未单独观测 Windows CRT 实际装载路径。同一次 Ubuntu 作业的整套 `make check` 随后通过。

后续 [Windows x64 运行 49012651872](https://github.com/laull9/RyuPy/actions/runs/49012651872/job/150755366495)
对 `9766c830` 的实际报表进程采样：目录版与单文件均唯一映射随包 `msvcp140.dll`；
目录版移走私有副本时，使用该宿主的 `System32` 版本且报表未变。
这不证明所有机器都有回退副本，也不把时间点采样当作逐符号绑定记录。

这一结果只覆盖上述报表、依赖版本和平台，不能替代其他复杂应用或性能验收。

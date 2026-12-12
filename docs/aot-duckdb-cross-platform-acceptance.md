# DuckDB 报表 NativeAOT 三平台搬迁验收

2026-12-12，受测源码 `b6c226d5f0b73b6221976c17f65d1b5b1868e2bc`，.NET SDK 10.0.403，Rust 1.99.1，CPython 3.9.25。使用 DuckDB 1.4.4、Jinja2 3.1.6、MarkupSafe 3.0.3 的真实 wheel。两份业务模块编译为 CIL，第三方依赖由随包 CPython 执行。

| 系统 | 目录 NativeAOT | 单文件 NativeAOT |
| --- | --- | --- |
| Ubuntu 24.04，Linux x64 | 通过 | 通过 |
| Windows Server 2022，Windows x64 | 通过 | 通过 |
| macOS 15，arm64 | 通过 | 通过 |

[CI 48976861510](https://github.com/laull9/RyuPy/actions/runs/48976861510) 以同次 CPython 为基准：删除临时构建输入后，把产物搬到新路径，隔离 PATH 和 Python 环境；50,003 条合成记录的只读 SQL 与 HTML 输出逐字节相同。按真实运行报告检查 Python 依赖模块来源；目录版移除 DuckDB 扩展后应失败；单文件核查退出后的临时解包清理。

Windows 随包的是来自 VS 2022 的微软签名 `msvcp140.dll`（14.44.35211.0），核对冻结字节和注册搜索目录。未单独证明运行中的 Windows 进程最终映射的是随包 CRT，而非主机已有的同名 DLL；也未据此验证未经配置的其他 Windows 机器。Ubuntu 的整套 `make check` 在记录本次产品结果时尚未结束。

这一结果只覆盖上述报表、依赖版本和平台，不能替代其他复杂应用或性能验收。

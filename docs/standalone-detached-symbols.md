# Linux 原生目录独立调试套件

仅 Linux glibc x64，须使用公开应用入口的显式 `--native --standalone` 或
`--native --mode standalone`。不能和 OneFile、压缩、provider、特殊实例、
trace 或旧 build 子命令混用。默认目录发布路径、符号、原独立 OneFile 套件与覆盖规则不变。

```sh
ryupy app.py --native --mode standalone --standalone-symbols detached -o out
out/app.detached/app.dist/app
```

只分发 `out/app.detached/app.dist/` **整个目录**，直接运行其入口；
不要拆出 `internal/` 或只分发入口。私下保留 `out/app.detached/symbols/`，
其中 `image/` 有相同入口的调试副本和原名 SDK `.dbg`，原/精简清单、
生成宿主源码、pair.json（schema 3，SDK、实际 Build ID、GNU debuglink/CRC、
Main 地址、文件摘要）可供离线核对。例如：

```sh
cd out/app.detached/symbols
addr2line -f -e image/app <pair.json 中 elf.address>
```

只在同一次构建的 SDK native、canonical publish 与完整 dist 中，入口及唯一
原名 SDK debug 文件分别逐字相同，且真实 ELF、符号、Build ID、debuglink/CRC
等满足独立调试合同时才外置。若 canonical 入口被重定位改写导致入口与 SDK
不同，首切拒绝，不依据相同 Build ID 猜测地址映射。实际运行目录只移走
`internal/<SDK host>.dbg` 和对应唯一 unclassified sidecar 清单项。
全部其他原生库、资源、许可、任意非选中 `.dbg`、真实 canonical marker、
目录和入口字节/权限保持。保留集在提交前再次逐字比较；普通默认发布不增加此核验。

完整构建/原 dist 留于独占的 `.ryupy-standalone-symbols-*.build` 私有目录。
精简目录和符号套件在同一外层候选下检查完成后，仅用一次同文件系统
不可覆盖的目录 rename 提交；已有 `.detached` 文件/目录/链接或末刻冲突均拒绝。
失败留下私有工作目录，不接管旧有效 dist 或其它用户文件。这是原子公开可见性，
不是对断电文件系统持久性或恶意文件系统的保证。

减小的是单独分发的运行目录。调试 kit 复制入口、符号及证据，和运行目录合计
可能更大（构建时还保留完整私有树）。不是 CPU、启动、内存优化，
也不是单文件、自解压、动态依赖闭合或删掉调试能力。

# Windows：为新的 AOT 输出目录启用 NTFS 压缩（可选）

磁盘空间紧张、又希望保留完整构建历史时，可以让 NTFS 透明压缩一个**全新的输出根**。RyuPy 的编译器、默认输出、失败诊断和历史保留策略均不变；这是构建机文件系统的选项，不是编译提速或减小交付文件字节数的开关。

在 Windows x64、本地固定 NTFS 卷和 PowerShell 7 下，从仓库根执行。父目录必须已存在，目标不能已存在，即使为空也不行：

```powershell
$root = .\scripts\new_ntfs_aot_root.ps1 'D:\build\myapp-compressed'
ryupy --native build .\myapp.py --onefile -o $root
```

以后仍用同一个 `-o $root`。脚本只对新建的空暂存目录启用压缩，确认属性后才把它改名为目标；不更改父目录 ACL、不压缩已有项目、不回收旧 attempt。整个新根中的 .build、.dist、.onefile 都可能继承压缩。要停用，可在**另一个新建的普通输出根**继续构建；不用更改或删除旧根。未支持的卷、重解析父路径和目标冲突明确拒绝，不做静默回退。

**实测边界：**[Windows x64 原版 tomli 2.0.1 A/B](https://github.com/laull9/RyuPy/actions/runs/51347929763)：同址重建一次后，两个 .build 各有 500 个文件，逻辑大小均约 546 MiB。普通/压缩两臂的文件数据流分配量分别为 546.83 / 298.61 MiB；不含卷级元数据。这不是固定节省比例。两臂各两份 OneFile 移除源码后运行，输出和退出状态与 CPython 3.12.13 相同；人为引入语法错误后，旧公开产物字节未变且保留失败日志。未测构建速度、运行速度或其他文件系统；CPU 成本和实际收益取决于输入、宿主和存储。单看文件的压缩属性或文件资源管理器的逻辑大小都不能验证收益。参见 [Microsoft：NTFS 压缩属性](https://learn.microsoft.com/en-us/windows/win32/fileio/compression-attribute)。

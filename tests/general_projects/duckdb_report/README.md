# DuckDB 报表：真实原生轮子的搬迁验收

两份业务源码默认编译为 CIL。入口读取带中文和空格的数据库路径，业务模块用
DuckDB 只读聚合 50,003 条合成记录，再用 Jinja2 渲染开启转义的 UTF-8 表格。
第三方包由随产品分发的 CPython 及其原生扩展执行，不是 DuckDB 或 Jinja2
已编译为 CIL 的证明。此例不依赖外部项目源码，也不读取用户数据库。

以 Linux x64、已安装 [构建依赖](../../../README.md) 的主机为例，在仓库根执行：

```bash
venv=$(mktemp -d)/venv
uv venv --python 3.9.25 "$venv"
uv pip install --only-binary=:all: --python "$venv/bin/python" \
  duckdb==1.4.4 Jinja2==3.1.6 MarkupSafe==3.0.3 packaging==25.0
python3 -B tests/general_projects/duckdb_report/run.py \
  --python "$venv/bin/python" --ryupy /absolute/path/to/ryupy
```

默认运行 JIT、目录 NativeAOT 和默认单文件入口；可重复传入
`--mode jit`、`--mode standalone`、`--mode onefile` 限定范围。
构建阶段需能取得对应 CPython 发行和许可、.NET NativeAOT 工具链及依赖。
Linux 原生闭包还需 readelf、patchelf 和可查询的系统包归属与许可证。

验收每次用临时 venv 副本生成同版本 CPython 对照；自动收集必须选中 DuckDB、
Jinja2 与传递依赖 MarkupSafe，不能顺带打入构建工具 packaging。删除私有源码、
venv 和构建目录后，在空 PATH、失效 PYTHONHOME/PYTHONPATH 和新工作目录中
运行搬迁产品。逐字节对照 HTML、标准流和原数据库，检查宿主关闭、libpython、
shim、模块实际路径及轮子归属。目录产品再移走 `_duckdb`，须报该扩展缺失且不生成
报表；单文件只搬可执行文件，核实独占临时解包树及退出清理。

### Windows 已加载映像（待对应 Windows 运行结果确认）

仅在 Windows 同时指定 `RYUPY_CPYTHON_REPORT` 和 `RYUPY_CPYTHON_WINDOWS_MODULES`
（以分号分隔的映像文件名）时，报告在加载 CPython 前、进入应用前和解释器关闭前
记录当前进程已映射的对应路径。它不会主动加载待查 DLL。枚举失败为 null，与空结果区分。
这是三个时间点的路径证据，不证明符号绑定，也不排除采样间曾短暂加载、卸载过其他映像。

- 目录与单文件正例保留原应用源码。在工作目录放置同名不可执行文本，必须观测到唯一
  随包 MSVCP140.dll 和与 Python 模块路径一致的原生扩展。已预载系统副本不算随包成功。
- 目录产品另移走私有 CRT，系统可能已有同名运行库。可接受明确的 System32 映射且
  报表相同，或 DLL 导入失败、两映像均未保留且没有报表；其他来源、重复或缺失快照均拒绝。
- `python -IB tests/general_projects/duckdb_report/test_windows_modules.py` 可回放判定和
  私有副本恢复逻辑；这不代替 Windows 实机运行。

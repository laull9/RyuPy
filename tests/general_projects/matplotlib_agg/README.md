# Matplotlib 3.9.4 官方示例的 Agg 搬迁验收

使用上游 [Stock prices over 32 years](https://github.com/matplotlib/matplotlib/blob/v3.9.4/galleries/examples/showcase/stock_prices.py)
的原始脚本和同版本 wheel 中的 Stocks.csv，不改写绘图逻辑，不把样例当作完整业务项目。
本地入口与上游脚本默认走 CIL；NumPy、Matplotlib、Pillow 等第三方包由随包 CPython 执行。
本门不验证交互式 GUI、任意主机字体或全部图库。

在 Linux x64 普通用户环境准备好 RyuPy 的构建依赖后，从仓库根运行。驱动执行前固定校验
上游脚本 SHA256，不接受改写文件或关闭断言的 `-O` 模式。上游文件、构建目录及报表都放在仓库外。

```bash
work=$(mktemp -d)
case_dir=tests/general_projects/matplotlib_agg
curl -fsSL https://raw.githubusercontent.com/matplotlib/matplotlib/v3.9.4/galleries/examples/showcase/stock_prices.py \
  -o "$work/stock_prices.py"
for version in 3.9.25 3.12.13; do
  uv venv --python "$version" "$work/$version"
  py="$work/$version/bin/python"
  uv pip install --only-binary=:all: --python "$py" -r "$case_dir/requirements.txt"
  "$py" -B tests/cpython/dependencies/test_manual_pages.py
  python3 -B "$case_dir/run.py" --python "$py" --gallery "$work/stock_prices.py" \
    --ryupy /absolute/path/to/ryupy
done
```

用 `--oracle-only` 替代 `--ryupy PATH` 可单独运行同版本解释器正反例。默认构建
standalone 和 onefile；可重复指定 `--mode jit`、`--mode standalone` 或 `--mode onefile`。
驱动检查：

- 安装清单中 fonttools 的 `share/man/man1/ttx.1` 仅登记在 `manual_pages`，不进运行载荷。
- 删除私有源码、venv 和构建树后，从另一个目录运行搬迁到中文空格路径的只读产品。
  目录产品的随包依赖只读；单文件以独立可写临时目录解包，退出时检查清理。
- 每臂独立可写 MPLCONFIGDIR。核对真实 libpython、shim、原生模块、默认配置、样式及字体来源。
  10 条时序共用 524 行数据；无本地 rc 时输出 600×800，调用方指定 80 DPI 时为 480×640。
  使用同次 CPython 生成预期，独立解码 PNG，对比所有 RGBA 像素和标准错误。
- 分别移走默认 matplotlibrc、ggplot 样式、DejaVu Sans 字体或 CSV，要求 CPython 和目录
  产品报出对应资源并且不生成图像。调用方 rc 不能替代随包默认配置。

本机 Linux x64 已分别用官方 PBS CPython 3.9.25（20251031）、3.12.13（20260807）
完成目录及单文件 NativeAOT 四臂。两个本地模块均为 CIL，第三方 wheel 仍由原版 CPython
执行。双配置逐像素匹配，缺资源反证限 CPython 对照和目录包；单文件没有修改载荷做反证。
[Linux x64 独立 CI](https://github.com/laull9/RyuPy/actions/runs/48997795362) 再次通过四臂。
实验矩阵另加入 macOS arm64 / CPython 3.12.13，结果需独立确认；尚无 Windows 或完整
Matplotlib 应用集合的通过结论。

macOS 初次 stock CI 的解释器对照通过，但原打包器把 Pillow 自带 OpenJPEG 的
发行版本 2.5.3 当成 ABI 版本，错误拒绝 LP64 `compatibility_version=7.0.0`。
核查 PyPI 的 11.3.0 CPython 3.12 arm64 wheel（SHA-256
`921bd305b10e82b4d1f5e802b6850677f965d8394203d182f078873851dada69`）：
消费端的 LC_LOAD_DYLIB 和库自身的 LC_ID_DYLIB 都声明兼容版本 7.0.0。
现在按 [dyld 的兼容字段](https://github.com/opensource-apple/dyld/blob/master/src/ImageLoaderMachO.cpp#L1101-L1125)
检查同名的实际 ABI，保留低兼容版本、名称和架构拒绝；独立审计同样检查该字段。

## Windows x64 验收边界

实验矩阵的 Windows Server 2022 臂使用 CPython 3.12.13（PBS 20260807）和相同上游脚本。
在 VS 2022 x64 开发者终端中使用 `Scripts/python.exe`、`target/release/ryupy.exe`，
其余驱动参数不变。只验证 Agg，不启动 Tk 或其他 GUI；完成与否以该臂实际结果为准。

- 通过已有的签名验证工具从 VS 2022 Redist 声明 MSVCP140.dll，校验随包副本及 NumPy
  OpenBLAS 的搜索目录。系统 PSAPI.dll 只按完整名称匹配，禁止随包附带同名副本。
- Windows 目录的只读属性不能禁止创建文件。驱动对私有副本临时设置当前用户的写入拒绝，
  先反证新建文件与追加现有文件都失败，再执行对照或产品，最后恢复权限再清理。

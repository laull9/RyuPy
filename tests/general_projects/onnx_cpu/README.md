# Linux x64：ONNX Runtime CPU 双输入搬迁差分

在隔离环境用 ONNX 1.19.1 现生成 IR 7 / opset 14 图，只做均值、转换、除、加、减。
输入为 float32 `[1,60,8]` 和 int64 `[1]`，输出为两份 float32 `[1]`。不使用外部模型、
用户数据、服务或 GPU。业务入口编译为 CIL，轮子和 CPU 内核由随包 CPython 与原生扩展
执行。此门不代表完整应用、跨平台支持、纯 CIL 或性能提升。

在具备 Linux NativeAOT 工具、readelf、patchelf、zstd 和真实 dpkg 归属的主机执行：

```bash
root=$(mktemp -d)
lane=tests/general_projects/onnx_cpu
uv venv --managed-python --python 3.11.14 "$root/ort"
uv venv --managed-python --python 3.11.14 "$root/gen"
uv pip install --link-mode=copy --only-binary=:all: --python "$root/ort/bin/python" -r "$lane/requirements.txt"
uv pip install --link-mode=copy --only-binary=:all: --python "$root/gen/bin/python" -r "$lane/generator.txt"
"$root/gen/bin/python" -IB tests/cpython/dependencies/test_site_hook.py
python3 -IB "$lane/run.py" --python "$root/ort/bin/python" --generator "$root/gen/bin/python" \
  --ryupy target/release/ryupy
```

使用 `--oracle-only` 替换 `--ryupy ...` 可只运行对照。默认验证目录与单文件，可传
`--mode standalone` 或 `--mode onefile`。在原版 3.11.14 的 `-IBS` 下显式加入同一组轮子，
不处理 .pth。固定的 coloredlogs 15.0.1 会在环境开关启用时自动配置日志；本例不依赖该副作用。
测试启用该环境开关并断言未导入 coloredlogs。默认构建须拒绝该钩子；仅凭
[明确排除声明](../../../docs/adr/0248-reviewed-site-hook-exclusion.md)才能接受原始九个轮子。
图生成工具不进入产品。

- 每臂使用新进程与目录。文件路径和同一图字节各推理三组，分别改变特征和长度。
  逐项核对有限值、形状、类型、解析值与同次解释器结果（绝对及相对容差均 1e-6）。
- 删除构建输入和私有 venv 后，只读搬迁，隔离 PATH 和 Python 环境，cwd 提供同名坏图。
  中文及空格位于搬迁或解包根；资源相对名仍为 ASCII。比较宿主模块、轮子清单和
  推理后 `/proc/self/maps` 的 pybind11、providers_shared 可执行映射，不据此宣称所有
  分发库都被加载。
- 十列输入要求在推理时明确报告第 2 维为 10 而需 8。另在导入前握手，分别移走本次
  私有模型或原生扩展，要求缺件对应的失败；单文件修改的仅为该次解包树，核对退出清理。

## macOS arm64 独立门

使用同一组版本与命令，在 macOS 15 arm64、Xcode 命令行工具和 zstd 下执行。
必须匹配官方 PBS 20260211；不需要自制动态库别名或 DYLD 搜索路径。先检查原始
Mach-O 加载命令，再在每个产品中核对部署副本、轮子归属与实际进程来源。

- 固定 ORT wheel 的 `onnxruntime_pybind11_state.so` 和 `libonnxruntime.1.23.2.dylib`
  各自只有系统加载边，前者没有加载后者的直接边。两者必须随包，但不主动加载
  版本库。打印实际映射状态，要求与本轮原版 CPython 一致。
- 推理后通过 [dyld](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man3/dyld.3.html)
  读取两份相同的已加载映像快照。须看到 ORT 扩展、NumPy 多维数组扩展、
  对应 OpenBLAS 以及本臂 libpython，产品还要看到已报告的 shim。排除
  `/usr/lib/`、`/System/Library/` 和产品独有的 shim 后，非系统 dylib 集必须相同。
  这是采样证据，不能据此排除瞬时装卸，也不证明逐符号绑定或 GPU 执行。
- 不改动 Linux 的 `/proc/self/maps` 来源合同。两平台都要求 CPUExecutionProvider、
  同次三组数值、两个加载方式、十列错误、移走模型和原生扩展后的独立失败与单文件清理。

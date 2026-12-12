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

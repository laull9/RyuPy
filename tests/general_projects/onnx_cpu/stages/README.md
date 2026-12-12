# Linux OneFile 首响应分解（诊断，不改变产品）

运行 `.github/workflows/onnx-onefile-stages.yml`（手动，或本目录变更）。
使用该工作流固定的 SDK、PBS 和两个 venv 后，可在仓库根目录运行：

```sh
lane=tests/general_projects/onnx_cpu
cargo test --locked --release -p ryupy-driver --lib onefile::
cargo build --locked --release -p ryupy-cli
python3 -IB "$lane/stages/test_stages.py"
python3 -IB "$lane/run.py" --python "$RUNNER_TEMP/ort/bin/python" \
  --generator "$RUNNER_TEMP/gen/bin/python" --ryupy target/release/ryupy \
  --stage-report "$RUNNER_TEMP/ort-stages.json"
```

- D=默认目录，S=默认单文件，I/T=同一诊断外壳关闭/开启计时。
  仅 S/D 代表未修改产品。默认缩进报告，两种发布复用同一次输入、模型和 CLI；
  继续逐字比对 provider 和报告，验证元数据、来源和真实推理。独立发布的内层入口不假定逐字相同。
- 从本次 S 的私有树镜像有序归档，调用原版 Pack.cs；
  完整压缩字节必须在 S 和诊断壳中均只出现一次。只在仓库外副本注入计时，
  不给产品引入新开关或代码。原解析器和插桩版运行同一 Tests.cs（路径、长度、
  计数、截断、尾随等），两者必须成功并报告相同计数。
- 每臂跑路径与字节模型、错宽、缺模型和缺扩展负例，再在只读产品目录下计时。
  全部是新进程、独立空临时目录，诊断壳不向应用传递开关，清理后才独占写本轮
  cwd 的 stages.bin；不占用应用三流。T 的读入、解码、落盘、文件及节点数必须与镜像一致。
- 热缓存、两轮预热剔除、20 个平衡随机区组。首响应截止父进程收到首次
  session.run 返回后的标记，含 IPC 和调度。Linux Stopwatch 和 perf_counter_ns
  须同域且实际时序成立。压缩流按需校验，无单独的全包哈希步骤；
  validation_tracking_rest 是解包扣除互斥计时的剩余值，含路径/边界/尾部校验、
  节点跟踪、缓冲区操作以及计时开销，不能当作纯校验成本。小文件缓冲可能在关闭时写出。
  spawn 截止 Process.Start 返回，child_to_first 从此到标记；子进程可能已先运行。
  after_first 含后续推理和映像审计，cleanup 含子进程/信号对象释放和删树，
  trace_and_exit 包括报告写出和父进程回收。
- 原始纳秒和各阶段逐样本加总核验。I/S、T/I、T/S 记录重编/布局和计时扰动，
  同时给出配对中位数、顺序分层、bootstrap 区间和样本内最大绝对差，非理论上界。
  先看 S/D 和扰动，再解释 T 的大项；不把分项中位数相加，不把墙钟差当 CPU
  消耗、推理加速、冷盘表现或另一台机器的结论。

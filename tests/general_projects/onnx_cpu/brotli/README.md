# 同一发布归档，四档 Brotli 实验

仅 Linux x64。触发 `.github/workflows/onnx-onefile-brotli.yml`；手工复跑沿用该工作流的
固定 .NET 10.0.403、原版 PBS、双虚拟环境和 Release CLI，运行：

```sh
lane=tests/general_projects/onnx_cpu
python3 -IB "$lane/brotli/test_profiles.py"
python3 -IB "$lane/run.py" --python "$RUNNER_TEMP/ort/bin/python" \
  --generator "$RUNNER_TEMP/gen/bin/python" --ryupy target/release/ryupy \
  --brotli-report "$RUNNER_TEMP/ort-brotli.json"
```

S 是 CLI 实际发布的默认 CompressionLevel.Optimal，不假定映射到哪个数值。
A/B/C 是用相同 Launcher.csproj、原始启动源码与发布参数单独链接的实验外壳，
仅把构建时压缩配置分别改为 BrotliCompressionOptions.Quality 1/6/9。
没有产品选项、没有新格式，也不改解压方式或复用提取目录。

先用默认设置重建，要求压缩字节在 S 内恰好出现一次。同一份 payload.raw
用四种设置压缩，每次用未改的 DecodedPayloadStream 回读，逐字比较归档并检查 EOF；
再要求各完整压缩流在各自未插桩与插桩外壳中各恰好出现一次。沿用原版/插桩版
Tests.cs、原始 CLI 清单和逐字 provider 比对。每档额外在小样本拒绝内容篡改、
原始长短错配和压缩截断、尾随；不改正式外壳。一次性校验所有外壳的真实推理、
错误宽度、缺模型与缺扩展，删除原始输入和临时构建树后在只读产品目录复跑。

- rows：未插桩外壳，同机热缓存新进程，首个 ORT 结果和完整退出。每臂两轮预热后
  20 个平衡区组；配对比值和中位差一律相对 S，bootstrap 区间仅供探索。
- profiles.outer_bytes 是完整发布单文件的实际字节数，不是 compressed，也不是
  probe_bytes。median_frontier 是未被其他臂同时以不更慢和不更大且一项严格更优
  支配的臂，仅按中位数描述；不据此宣布优胜或修改默认配置。
- probe：另跑两轮预热与 8 个平衡区组，沿用 stages 的分项、严格时钟和字节守恒。
  分项只归因方向，不代替未插桩端到端时间。
- pack_ns 是测试工具每档一次的新进程内流式压缩时间（含打开和关闭，排除回读）。
  publish_ns 为实验外壳单次 dotnet publish 墙钟；S 没有独立发布时钟。
  builds.S.build_ns 是 CLI 全程，不能与前两者相除。三者均不用于推理速度结论。

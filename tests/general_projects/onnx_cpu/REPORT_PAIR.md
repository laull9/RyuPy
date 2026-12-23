# Linux x64：provider 报告紧凑排版配对

候选 `--compact-provider-report` 只适用于自动 provider 构建，默认关闭。生成配置、依赖闭包、
许可证、文件清单、归属与完整静态接口目录不变，只有最终 `cpython-provider.json` 从缩进改为
紧凑 JSON。没有省略目录、外置侧件、改变 schema 或增加运行时解析。无 provider、显式 JSON、
仅运行/转储、与原生模式冲突均拒绝。不要将排版改动解释为 ORT 推理吞吐提升。

按本目录 README 准备同一组轮子和独立生成器，使用 SDK 10.0.403、PBS 3.11.14+20260211、
同一个 Release CLI。原有验收仍默认使用完整排版。配对入口：

```bash
python3 -IB "$lane/test_report_pair.py"
python3 -IB "$lane/run.py" --python "$root/ort/bin/python" --generator "$root/gen/bin/python" \
  --ryupy target/release/ryupy --pair-report "$root/ort-paired.json"
```

结果必须位于仓库外新文件。A 为默认，B 加一个排版选项。两种交付各编译两次，镜像构建顺序；
单次 CLI 墙钟不含前置 hook 拒绝、产物核验、移动、后续运行；缓存不对称，不能据此判定构建加速。
目录使用公开 app.dist/internal，OneFile 使用其私有 flat app.dist 比较，外壳另称实测字节数。
代码和输入、CLI、配置、shim、Python 树及其他运行资源逐字对照，完整报告以严格 JSON 值比较，
另验清单路径与实际尺寸。独立链接的 app、调试文件、外层 artifact 清单不承诺二进制可复现；
报告字节差、目录总差和 Brotli 外壳总差不能互相替代。仅归档数值和公开版本/来源，不上传运行载荷。

删除私有输入及原发布目录后，在已搬迁产品上按原门验证路径、字节两种推理和三项负例。
测量仅走路径，两个顺序各热身一次，随后每种交付以固定种子随机排列 20 对 AB/BA。
每次新进程、新工作和解包目录，文件缓存已热，不清系统缓存。计时从 Popen 前到父进程接收
首个 session.run 返回后的 flush 标记，包含解释器、解包、ORT 初始化、首次推理和管道传输，
另记进程结束（含其余调用、宿主诊断及关闭清理）。每个样本仍校验三组结果及实际加载位置，
失败不丢样本重跑。统计保留原始纳秒、分层中位数和 MAD、全体逐对 B/A 比率和描述性 bootstrap
区间；同一 runner 可能有时间相关性，区间不是跨平台或跨机器保证。

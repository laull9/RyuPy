# FastAPI 真实回环 TCP 合同

独立于原 TestClient 验收。沿用同一上游项目与 19 个固定依赖，按上游 uv.lock
补充 Uvicorn 0.41.0、Click 8.3.1（Windows 另加 Colorama 0.4.6）。
从仓库根执行，依赖和构建结果均置于仓库外：

```bash
uv venv --managed-python --python 3.13.3 /tmp/ryupy-web
uv pip install --only-binary=:all: --python /tmp/ryupy-web/bin/python -r tests/general_projects/fastapi_tcp/requirements.txt
python3 -IB tests/general_projects/fastapi_tcp/check.py --python /tmp/ryupy-web/bin/python --ryupy target/release/ryupy
```

省略 `--ryupy` 只运行 CPython 对照。指定 CLI 默认覆盖 standalone / onefile，
可用 `--mode` 单选。入口和六组业务模块显式交由随包 CPython 执行，不计入 CIL 覆盖。
删除临时源码、虚拟环境和构建目录后，仅在中文空格路径运行搬迁产物。
每臂使用独立外部 SQLite 文件、两次进程和不同工作目录；只有 UUID 经验证后归一化。
对比状态、缓存头、原始 JSON 响应体；不比较服务器时间和传输头。

Uvicorn 只监听 127.0.0.1 的系统分配端口，单进程 asyncio/h11，不启用热更新。
测试包装器代建空表，在私有文件通知后正常关闭 lifespan 并释放连接池。
父进程检查退出码、监听终止、数据库落盘、宿主报告和单文件临时目录清理。
首个健康响应与后续请求分别计时，仅供诊断，不代表吞吐量或多进程部署结果。
超时强杀视为失败；本合同不验证强杀恢复、系统信号转发、外部网络或生产迁移脚本。

## 已发现的关闭问题

Linux x64 [首次 CI](https://github.com/laull9/RyuPy/actions/runs/48988938740)
中，CPython 对照通过，目录 NativeAOT 搬迁后能启动并完成首轮 HTTP 请求；
协作退出时，Uvicorn 恢复上一任信号处理器收到无效值，进程非零退出。
首轮未完成重启与单文件运行，不能记为产品通过。保留未修改的 Uvicorn
信号生命周期，避免用测试专用绕路掩盖宿主行为。

Linux/macOS 的独立 NativeAOT 委派入口现在借用 SIGINT：通过原版 CPython
`_signal` 安装 `default_int_handler`，Finalize 后还原宿主的原生处理器；
保留继承的 `SIG_IGN`，不接管 SIGTERM 或 SIGQUIT。新增两个独立启动
校验实际递送、替换和恢复，以及进程继承忽略；HTTP 用例仍运行未修改的
Uvicorn。此变更不覆盖 JIT、普通嵌入或外层启动器收到系统信号后的转发策略。

[首次三平台运行](https://github.com/laull9/RyuPy/actions/runs/48989598495)
在 macOS 观察到同一退出异常；Windows 的首个阻断发生在产物构建，
Pydantic 原生扩展导入 [Windows 的 BCryptPrimitives.dll](https://learn.microsoft.com/en-us/windows/win32/seccng/processprng)。
仅将这个已知系统 DLL 的完整名称纳入 Windows 系统依赖，不复制系统文件。
离线读取这组固定 Windows wheel 的 9 个 PE 映像，除 Python 自身和系统 DLL 外，
仅需 `VCRUNTIME140.dll` / `VCRUNTIME140_1.dll`；同版官方 PBS 安装包含两者。
这说明包清单闭包，不代替 Windows 上的实际加载测试。

Linux x64 本机用 [修复提交 8712401](https://github.com/laull9/RyuPy/commit/8712401becee60dfc09d8a34a0d8bb3bdd831998)
重建 Release CLI。CPython 3.13.3 的目录版与单文件版均通过本页 TCP 及新增 SIGINT
合同；另用 CPython 3.9.25 构建最小委派入口，目录版删除输入后搬迁通过 SIGINT
默认与继承忽略两臂。后者不是 FastAPI 3.9 兼容证明。

## 可选：Linux 同机 HTTP/SQLite 配对测量

在上面的固定环境中运行（驱动也用 CPython 3.13.3）：

```bash
/tmp/ryupy-web/bin/python -IB tests/general_projects/fastapi_tcp/test_tcp_load.py
/tmp/ryupy-web/bin/python -IB tests/general_projects/fastapi_tcp/check.py \
  --python /tmp/ryupy-web/bin/python --ryupy target/release/ryupy \
  --expected-rid linux-x64 --profile /tmp/ryupy-tcp.json
```

输出路径须在仓库外且不存在。去掉 `--ryupy` 和 `--expected-rid` 仅校验
CPython 单臂。默认验收不执行负载；开启后先完整执行原合同，复用已搬迁
产物，不支持只挑一个产品。每轮依次运行三臂，六轮覆盖所有排列；每次独立启动、
新数据库、独立目录，CPython 源码副本在该进程结束后删除。产品依旧禁用
PATH 并注入无效 Python 路径，逐次核对正常退出、模块来源和 OneFile 解包清理。

- 启动：从创建进程前至收到并验证首个健康响应，包括进程启动、路由和表初始化、
  端口文件轮询（10 ms 间隔）及单文件解包；未清系统页缓存，不是冷机计时。
- 热负载：单连接、单客户端、闭环回环 TCP。先 POST 96 行；按球衣号逐条查库，
  不走列表缓存，预热 32 次再测 576 次；单行 PUT 预热 8 次再测 96 次，
  每次独立更新。逐条读回新值，退出后独立只读核查 SQLite 全表和完整性。
- JSON 保留轮序、依赖版本、入口文件 SHA-256 和各批次原始纳秒样本。延迟从请求发起
  至读完响应体；吞吐按整个批次墙钟计算，包括状态与头校验，不含批次外的 JSON
  校验。汇总取各轮指标中位数（每轮 p95 用最近秩），配对比为逐轮产品值除以
  CPython 再取中位数。启动比越小越好，吞吐比越大越好。不据此推断多客户端
  饱和吞吐或业务代码 CIL 加速。

### 保留完整进程样本（schema 2）

WIP 中已触发本工作流的提交，只有在提交说明含 `[tcp-profile]` 时才让 Linux 非裁剪
任务复用已构建的两个产品加测，并上传 `tcp-profile.json`。不新增构建，其他任务不变。
`contract` 单列原始功能验收（先在新库运行，再重启读写同一库）；不混入六轮
`samples`，后者每个进程均用新库。记录 CPython、CLI、入口和两个产品的 SHA-256；
应用及依赖仍由随包 CPython 执行，不能视为 CIL 业务提速。

`startup_ms` 从启动前到首个健康响应，`work_ms` 至负载结束（含播种、预热、校验），
`stop_ms` 从请求关闭前到父进程 wait 返回，`process_ms` 为三者之和（含启动和关闭，
不含退出后独立复核）。保留退出码、合并输出摘要及原合同的标准化 HTTP 记录摘要；
产品包含宿主审计与清理成本。时间比均按产品/CPython 配对，越低越好。热请求只看
独立 GET、PUT 批次，不以进程耗时推算。共享机器不给性能承诺。

### 首轮实测：共享 Linux x64 跑机

使用 `4e53b163` 冻结 Release CLI 与 CPython 3.13.3，六轮 18 个
独立进程全部通过原合同及额外负载；每轮每臂测 576 次真实查询、96 次提交。
原始报告 SHA-256 `e512c7ab2ba789c5b6213ba1f30eef150fa40258ac99b1efb839a309501e0ed4`。

| 形态 | 启动至健康 ms | 热查询 req/s | 热更新 req/s | 查询 p95 ms | 更新 p95 ms |
|---|---:|---:|---:|---:|---:|
| CPython | 1699 | 810.6 | 211.7 | 1.614 | 9.706 |
| 目录 | 1996 | 683.5 | 235.6 | 2.658 | 6.691 |
| 单文件 | 3999 | 739.3 | 141.3 | 1.735 | 13.313 |

逐轮相对 CPython 配对中位：目录启动 **1.178×**、查询吞吐 **0.889×**、更新
吞吐 **0.997×**；单文件分别为 **2.374×、0.961×、0.617×**。配对比不等于表中
中位数之比。共享机器有其他构建和 I/O，更新吞吐波动大；这些数字不能证明
目录更新更快或建立通用性能承诺，需独占跑机复验。该次目录总逻辑大小 621,114,803
字节，单文件 138,342,824 字节；暂未把缩包实验混入本轮对照。

## 可选：Linux x64 基础发行调试节裁剪

实验开关 `RYUPY_CPYTHON_STRIP_DEBUG=1` 只用于构建；缺省或为 0 保持原包。
面向已审计的官方 PBS Linux x64 常规共享发行。发布前的私有目录中，仅将
`libpythonX.Y.so.1.0` 与真实同源别名 `libpythonX.Y.so` 改为两份较小的普通文件；
不碰官方缓存、稳定 ABI 文件、wheel 原生扩展或其他平台。保持两种加载名，不放宽
单文件不接受符号链接的约束。生成工具是 GNU `objcopy --strip-debug`；先比较
原始 ELF 程序头及映射内容（只允许节表索引字段改变），再执行既有重定位。
发布报告 `libpython_strip_debug` 包含此阶段的两个路径、单份裁剪前后字节与核验说明。
去除调试信息会影响符号化调试；不接受不匹配的发行或只裁剪一半的应用。

在本测试中加 `--strip-debug` 可在隔离构建进程传入该开关，
检查实际重定位后的两份文件及阶段报告；原始 TCP、重启、SQLite、清理条件照常执行。
隔离的既有目录产品验证中，使用同版本原始库裁剪后再重定位，逻辑总大小从
621,114,803 降至 197,621,171 字节。正式单文件大小、启动和吞吐需另行实测；
不能把这次目录复制验证等同于生产开关已验收。

[Linux x64 正式开关复测](https://github.com/laull9/RyuPy/actions/runs/48998512769)
已通过目录和单文件两臂的完整交付门；两种产物重定位后的 libpython 与别名均由每份
249,855,152 字节的输入，变为每份 38,168,729 字节的加载文件。

需要对比实际包体和首响应时，在上面的真实 TCP 命令改用
`--compare-strip /tmp/ryupy-strip-compare.json`，不要与 `--strip-debug`、
`--profile` 或 `--mode` 并用。关闭与启用分别构建两种形态，四臂均先跑原始完整验收，
再以八对独立启动测压缩前/后从启动到健康响应的配对时长。每个形态各四次先跑未裁剪、
四次先跑裁剪，形态顺序也交替。包体为逻辑文件字节数，不计目录项或稀疏块。
计时不清系统缓存，不代表真实冷机启动或热请求吞吐。

### 可选 Linux 单文件分项

与上面的双形态 --profile 同时传 `--stage-report /tmp/tcp-stages.json`（两个新文件、
`--expected-rid linux-x64`、不裁剪），或在触发现有工作流的推送末次提交写
`[tcp-stages]`。仅 Linux stock 额外运行；tcp-profile 原始报告的 SHA256 同时写入
tcp-stages。此项不改应用、默认发布物或产品启动参数。

- D/S 为真实目录和单文件。I/T 是相同私有诊断壳关闭/开启计时：复用 ONNX stages，
  使用真实 probe 入口名重镜像，要求完整 Brotli 资源在 S 和诊断壳中各恰好出现一次，
  两版解析器通过相同测试。删除构建、镜像、源和环境副本后复查 I/T 首启、重启和
  CP 合同；四臂各预热两次，再跑八组平衡顺序，每进程重新建库、同样的 576/96 负载。
- 首响应截止首个健康请求返回；总计时到父进程观察到正常退出，包含关停轮询误差。
  先看 S/D，再看 I/S、T/I、T/S 的扰动，只有 T 有分项。时间单位 ns；按原始行
  守恒，不相加各中位数。child_to_first 从 Process.Start 返回起算，含宿主、服务启动
  和就绪轮询；validation_tracking_rest 包含校验、跟踪、缓冲和探针开销，不是独立
  全包哈希。解包写入可能在关闭时刷出。after_first 含后续业务和子进程退出；
  cleanup 含对象释放和删树，trace_and_exit 含计时写出和父进程回收。

### 正式 CLI 组合对照（Linux x64，非默认）

触发同一工作流的提交末条消息带 `[tcp-release]`（与 `[tcp-stages]` 同时出现则后者优先）。
本地按上述固定环境使用 `check.py --python <venv>/bin/python --ryupy target/release/ryupy
--expected-rid linux-x64 --profile /tmp/profile.json --release-report /tmp/release.json`，
须为两个新文件，输出目录位于仓库外。仅 WIP Linux stock 增加三次单文件正式构建和配对。
对照保留 CPython 委派、所有模块和原始来源，不测纯 CIL。P 是 CPython 3.13.3；
其余均为相同 `ryupy probe.py --mode onefile`、同一组模块参数，按下列顺序累加：

* A：默认。
* B：加 `--strip-libpython-debug`。仅受支持的 PBS，去掉两个 libpython 副本的 DWARF，
  需留存未裁剪原件、最终打包后再签名。
* K：再加 `--compact-provider-report`，仅改变 JSON 排版。
* C：再加 `--onefile-compression balanced`，构建期使用 Brotli 6；不改变解析格式。

比较 K/B、C/K 只解释前一条件下的增量，不假设无交互或将其他机器的增益相乘。
清单逐文件核量；B/K/C 审计报告全字段相等，跨 A 仅归一两份 libpython 大小和新增裁剪
证据。运行文件逐项比较 SHA256；独立链接的 probe、SDK .dbg、外层清单不要求字节相等。
镜像仅验证完整压缩流唯一、回读和 EOF。只执行 CLI 发布的实际产品，清理构建输入后逐臂
验证首启/重启和 SQLite，再各预热两次、十轮平衡顺序，每进程同样 576/96 计量。
仅组合对照的采样使用 1ms 轮询 wait4；相比常规 profile 的 wait(timeout) 降低退出轮询
量化，禁止跨两表相减。单次构建到搬迁的耗时受缓存和顺序影响，不作构建提速依据。
cpu_ms 是已等待子树的用户+系统 CPU，peak_kib 是 Linux 最大
单进程峰值而非同时驻留总和。SDK、CLI、轮子和程序身份由同次原始 profile 摘要关联。

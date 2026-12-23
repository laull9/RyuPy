# FastAPI + Uvicorn 真实 TCP：三平台 NativeAOT 验收

2026-12-12 在实验分支验证固定上游 fastapi-restful 源码、Uvicorn 0.41.0
以及官方 PBS 常规 GIL CPython 3.13.3（20250529）。
验收用 [fastapi_tcp/check.py](../tests/general_projects/fastapi_tcp/check.py)；
依赖、复跑命令和既有 POSIX 信号合同见 [TCP 用例说明](../tests/general_projects/fastapi_tcp/README.md)。

## 冻结对照与结果

- [修复前 574810f](https://github.com/laull9/RyuPy/actions/runs/48994428722)：
  Windows 的真实目录和单文件均先通过独立的无服务委派返回；真正的 TCP 进程完成首轮
  HTTP、Uvicorn shutdown、连接池释放和事件循环关闭，但原生入口释放 Python 引用后、
  首个托管返回标记前以 `0xC0000409` 停止。两个模式均未达到重启或 atexit 门。
  相同的 CPython 对照和 Linux、macOS 产品均通过。
- [b5b956e](https://github.com/laull9/RyuPy/actions/runs/48994990966)：
  只在 Windows NativeAOT 所属线程执行首次显式委派 `__main__` 时，不额外插入外部
  合成调用帧。保留租约、GIL、异常转接与容器往返；`rp_run_entry` 仍由原版 CPython
  执行源码，建立真实的 Python 主帧。普通嵌入、Windows JIT、已有调用点及 POSIX 均不
  改路。独立对照检查顶层没有额外父帧；真实负载仍按原 Uvicorn 生命周期运行。
  修复说明哪一项路径变更足以消除观察到的失败；`0xC0000409` 本身不能指认底层异常子码。
- [包含后续运行时改动的 4e53b16](https://github.com/laull9/RyuPy/actions/runs/48995266489)
  再次通过全部六臂。两轮由 stock CI 分别构建而非复用单一产品。

| runner / RID | 目录 | 单文件 |
|---|---|---|
| Ubuntu 24.04 / linux-x64 | 通过 | 通过 |
| macOS 15 / osx-arm64 | 通过 | 通过 |
| Windows Server 2022 / win-x64 | 通过 | 通过 |

## 合同边界

每臂都验证原生入口格式、删除私有源码/虚拟环境/构建目录后的中文空格路径搬迁、
净化 PATH 并污染 PYTHONHOME/PYTHONPATH 的独立启动。实际 Uvicorn TCP 共 14 个请求、
两个进程；对照 OpenAPI、校验错误和冲突、缓存状态和原始 JSON，只有已经验证的同一个
随机 UUID 被归一化。独立 SQLite 查询验证跨进程持久化、完整性和删除；另验载入的
Python/扩展来源、Python atexit、托管关闭阶段、端口关闭和单文件解包清理。
Linux/macOS 另以同一产物验证真实 SIGINT 和继承忽略，Windows 不借用 POSIX 信号结果。

这是一个真实应用的交付结果，不是通用兼容率。NativeAOT 加载器为原生程序；入口与六组
业务模块仍由随包 CPython 委派执行，不计为 CIL 覆盖。热吞吐、并发与生产多进程部署不
由这个合同证明；日志中的首个健康响应只用于故障定位。

## Linux x64 可选缩包：同机配对对照

[Ubuntu 24.04 job 150711608288](https://github.com/laull9/RyuPy/actions/runs/48999205794/job/150711608288)
在 `40875ce` 上分别构建未裁剪、裁剪的目录与单文件；四臂都先通过上述搬迁、
14 次 HTTP、SQLite 跨进程持久化及退出验证。之后每形态各八对独立进程交替启动，
记录从启动到首个健康响应的时长。开关 `RYUPY_CPYTHON_STRIP_DEBUG=1` 仍为可选。

| 形态 | 逻辑字节：原版 → 裁剪 | 首响应中位 ms：原版 → 裁剪 | 配对比（裁剪/原版） |
|---|---:|---:|---:|
| 目录 | 615,581,903 → 192,088,748 | 1889.82 → 1887.18 | 1.0004 |
| 单文件 | 138,367,416 → 56,496,568 | 3626.10 → 2687.28 | 0.7433 |

目录和单文件分别减少约 68.8% 和 59.2% 字节。目录的启动未见改善；
单文件配对中位首响应下降约 25.7%。本轮未清理系统文件缓存、未测量冷机启动、
热请求吞吐或其他平台，也没有把结果和上一节不同机器的数据做减法。

### 仅限使用此 Linux FastAPI 目录包的库名诊断

[官方三臂对照](https://github.com/laull9/RyuPy/actions/runs/49003425835/job/150725291311)
在 `560aa9ee` 的同一已裁剪目录包上，分别复制后保持两名、去掉无版本
`libpython3.13.so`、去掉配置指定的 `libpython3.13.so.1.0`。
第一和第二臂都在同样的 HTTP 与 SQLite 跨进程重启场景中通过，且从当下副本加载
`.so.1.0`；第三臂按预期报缺少指定库，未启动服务。16 个 ELF 审计中，仅 shim 和
稳定 ABI 库 `libpython3.so` 的动态依赖指向 `.so.1.0`。

这是固定应用的诊断，不排除其他扩展运行期间按别名动态加载。两种发布形态仍保留
两个加载名；此测试没有改变目录或单文件的打包策略，也未测省略别名后的整包大小。

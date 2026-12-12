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

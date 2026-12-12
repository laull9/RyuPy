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

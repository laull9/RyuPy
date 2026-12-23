"""在临时项目内启动上游 FastAPI；仅测试进程通过私有工作目录协作退出。"""
import asyncio
import atexit
from pathlib import Path
import sys


def probe_sigint(mode):
    """独立短进程验证 Python 接管、收到中断和恢复，不打开 TCP。"""
    import signal

    initial = signal.getsignal(signal.SIGINT)
    if mode == 'ignore':
        assert initial == signal.SIG_IGN
        signal.raise_signal(signal.SIGINT)
        assert signal.getsignal(signal.SIGINT) == signal.SIG_IGN
    else:
        assert initial is signal.default_int_handler, initial
        calls = []
        previous = signal.signal(signal.SIGINT, lambda number, frame: calls.append(number))
        signal.raise_signal(signal.SIGINT)
        assert calls == [signal.SIGINT] and previous is initial
        signal.signal(signal.SIGINT, previous)
        try:
            signal.raise_signal(signal.SIGINT)
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError('恢复后未收到 KeyboardInterrupt')
    print(f'SIGINT {mode}: ok')


if sys.argv[1:] in (['--probe-sigint-default'], ['--probe-sigint-ignore']):
    probe_sigint(sys.argv[1].rsplit('-', 1)[-1])
    sys.exit(0)

def mark(stage):
    # 每次写入后关闭文件，即使原生进程异常退出也能定位最后经过的阶段。
    with Path('lifecycle').open('a', encoding='ascii') as trace:
        trace.write(stage + '\n')


if sys.argv[1:] == ['--probe-entry-return']:
    # 同一委派入口正常返回，不导入 HTTP/ORM 依赖，也不经 SystemExit 异常路径。
    # Windows NativeAOT 入口与原版 Python 一样不暴露额外合成父帧。
    if sys.platform == 'win32':
        assert sys._getframe().f_back is None
    atexit.register(mark, 'python-atexit')
    mark('entry-only-return')
    print('plain delegated entry returned', flush=True)
else:
    import uvicorn
    from databases.player_database import Base, async_engine
    from main import app


    class LocalServer(uvicorn.Server):
        async def main_loop(self):
            # 进入 main_loop 时 lifespan 已完成，监听套接字由系统分配，避免抢占端口。
            host, port = self.servers[0].sockets[0].getsockname()
            assert host == '127.0.0.1' and port > 0
            pending = Path('port.tmp')
            pending.write_text(str(port), encoding='ascii')
            pending.replace('port')
            await super().main_loop()

        async def on_tick(self, counter):
            if Path('stop').exists():
                if not self.should_exit:
                    mark('stop-observed')
                self.should_exit = True
            return await super().on_tick(counter)


    async def serve():
        assert sys.version_info[:3] == (3, 13, 3)
        assert uvicorn.__version__ == '0.41.0'
        async_engine.echo = False
        # 上游部署在入口脚本中迁移；此处只为测试建立隔离空库，不改业务路由。
        async with async_engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        server = LocalServer(uvicorn.Config(
            app, host='127.0.0.1', port=0, workers=1, reload=False, loop='asyncio',
            http='h11', ws='none', lifespan='on', access_log=False, log_level='warning',
            use_colors=False, proxy_headers=False))
        try:
            await server.serve()
            mark('uvicorn-returned')
            assert server.started and not server.lifespan.error_occurred
            assert not server.lifespan.shutdown_failed and Path('stop').exists()
        finally:
            mark('dispose-started')
            await async_engine.dispose()
            mark('dispose-finished')


    atexit.register(mark, 'python-atexit')
    asyncio.run(serve())
    mark('event-loop-closed')
    print('lifespan closed; database disposed', flush=True)

"""在临时项目内启动上游 FastAPI；仅测试进程通过私有工作目录协作退出。"""
import asyncio
from pathlib import Path
import sys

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
        assert server.started and not server.lifespan.error_occurred
        assert not server.lifespan.shutdown_failed and Path('stop').exists()
    finally:
        await async_engine.dispose()
    print('lifespan closed; database disposed')


asyncio.run(serve())

显式 native-compile-units 的新切只接受真实立即调用 getattr(receiver, 'exec'/'compile'/'eval')，在原条件求值和参数求值前捕获实际 getter 与 receiver。真正 native builtins 冷注册对象、实际缓存模块、原始 getter 委托和本次选中的 canonical callable 缺一不可。其他 callable 仍收到真实原参数；若其他来源返回同一个 canonical callable，本切不冒领代码执行权。隐藏目标只可消费一次，不成为 Python 可见值。

跨模块转发的真实接收者不依赖公开 __name__。导入失败世代、同名本地源码和缓存替换均独立验证。未知动态文本、无显式命名空间的普通函数/模块 frame、持续储存 alias=getattr(...) 的证据仍不获权限。真实 code 已封存，业务无运行期 Python 文本解析。

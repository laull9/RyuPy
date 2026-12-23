# 源先热，失败的目标必从缓存移除；重试必须重新读取源中被修改的 __all__。
import exports
try:
    import consumer
except AttributeError as exc:
    print(str(exc))
exports.__all__ = ["omega", "_private", "omega"]
import consumer
print(consumer.omega, consumer._private, consumer.marker(), exports.marker())

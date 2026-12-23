# 真正的 NullHandler 与父层传播、类型身份、活动实例状态。
import logging
import io

class Poison:
    def __str__(self):
        raise RuntimeError("unexpected format")
    def filter(self, record):
        raise RuntimeError("unexpected filter")

handler = logging.NullHandler(level="ERROR")
silent = logging.getLogger("quiet.child")
silent.setLevel(logging.DEBUG)
silent.propagate = False
silent.addHandler(handler)
silent.addHandler(handler)
handler.filters.append(Poison())
handler.setFormatter(Poison())
silent.warning(Poison())
silent.error(Poison())
print("type", type(handler) is logging.NullHandler, handler.__class__ is logging.NullHandler,
      isinstance(handler, logging.Filterer), isinstance(handler, logging.Handler), not isinstance(handler, logging.StreamHandler))
print("mro", logging.NullHandler.__mro__ == (logging.NullHandler, logging.Handler, logging.Filterer, object))
print("filters", len(handler.filters), handler.filters is handler.filters, handler.filters is not logging.NullHandler().filters)
print("level", handler.level, handler.get_name(), handler.lock, len(silent.handlers))
handler.name = "quiet"
print("name", handler.get_name(), handler.createLock(), handler.acquire(), handler.release(),
      handler.handle(Poison()), handler.emit(Poison()), handler.flush(), handler.lock)
handler.close()
print("closed", handler._closed, silent.handlers[0] is handler)
parent = logging.getLogger("quiet")
out = io.StringIO()
stream = logging.StreamHandler(out)
parent.addHandler(stream)
parent.propagate = False
silent.propagate = True
silent.warning("visible %s", "event")
print("propagated", out.getvalue().strip(), silent.parent is parent)
print("stream types", type(stream) is logging.StreamHandler, issubclass(type(stream), logging.Handler),
      isinstance(silent, logging.Filterer), type(logging.root) is logging.RootLogger)
silent.propagate = False
silent.removeHandler(handler)
old = logging.lastResort
logging.lastResort = logging.NullHandler()
silent.error(Poison())
logging.lastResort = old
print("removed", len(silent.handlers))

# 同步真实原生 captureWarnings：独立记录上下文、日志传播与恢复（不读取源码路径）。
import io
import logging
import warnings

sink = io.StringIO()
logger = logging.getLogger("py.warnings")
logger.propagate = False
logger.addHandler(logging.StreamHandler(sink))
warnings.simplefilter("always")
with warnings.catch_warnings(record=True) as rows:
    warnings.warn("recorded", stacklevel=1000000)
    logging.captureWarnings(True)
    warnings.warn("redirected", stacklevel=1000000)
    print(len(rows), str(rows[0].message))
# catch_warnings restores the current hook but not logging's saved hook.
with warnings.catch_warnings(record=True) as rows:
    logging.captureWarnings(True)
    warnings.warn("still recorded", stacklevel=1000000)
    print(len(rows), str(rows[0].message))
logging.captureWarnings(False)
logging.captureWarnings(True)
warnings.warn("fresh capture", stacklevel=1000000)
logging.captureWarnings(False)
print(repr(sink.getvalue()))

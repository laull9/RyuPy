import io
import logging
import sys
import warnings
import capture_worker

mode = sys.argv[1]
logger = logging.getLogger("py.warnings")
logger.setLevel(logging.WARNING)
sink = io.StringIO()
stream = logging.StreamHandler(sink)
stream.setFormatter(logging.Formatter("%(levelname)s|%(name)s|%(message)s"))
old_stderr = sys.stderr
events = []
prior_get_logger = logging.getLogger
prior_null = logging.NullHandler

class CountWarning(UserWarning):
    def __str__(self):
        events.append("format")
        return "counted"

def get_logger(name=None):
    events.append("get:" + name)
    return prior_get_logger(name)

def new_null():
    events.append("null")
    return prior_null()

def show_records(label, rows):
    print(label, len(rows))
    for item in rows:
        print(str(item.message), item.category.__name__, item.filename, item.lineno)

def hook(message, category, filename, lineno, file=None, line=None):
    events.append(str(message))

def warn(text):
    warnings.warn(text, stacklevel=1000000)

warnings.simplefilter("always")
if mode == "old-default":
    err = io.StringIO()
    sys.stderr = err
    try:
        warn("baseline")
        warnings.filterwarnings("ignore", "hidden")
        warn("hidden")
        warnings.simplefilter("error")
        try:
            warn("error")
        except UserWarning as e:
            print("error", str(e))
        sys.stderr = None
        warnings.simplefilter("always")
        warn("absent-stderr")
    finally:
        sys.stderr = old_stderr
    print("stderr", repr(err.getvalue()), len(logger.handlers), repr(sink.getvalue()))
elif mode == "old-record":
    with warnings.catch_warnings(record=True) as outer:
        warn("first")
        with warnings.catch_warnings(record=True) as inner:
            warn("inner")
            show_records("inner", inner)
        warn("restored")
        show_records("outer", outer)
    print(len(logger.handlers), repr(sink.getvalue()))
elif mode == "old-null":
    root = logging.getLogger()
    root.addHandler(stream)
    fallback_sink = io.StringIO()
    fallback = logging.StreamHandler(fallback_sink)
    old = logging.lastResort
    logging.lastResort = fallback
    try:
        n = logging.NullHandler()
        logger.addHandler(n)
        logger.warning("parent %s", "line")
        logger.propagate = False
        logger.warning("silent")
        print("null", type(n) is logging.NullHandler, logger.handlers[0] is n, isinstance(n, logging.Handler), len(logger.handlers))
        logger.removeHandler(n)
        logger.warning("fallback")
        print("dispatch",repr(sink.getvalue()),repr(fallback_sink.getvalue()))
    finally:
        logging.lastResort = old
elif mode == "toggle":
    logger.propagate = False
    logger.addHandler(stream)
    err = io.StringIO()
    sys.stderr = err
    try:
        print("toggle", logging.captureWarnings(capture=True))
        logging.captureWarnings(True)
        capture_worker.issue("routed")
        logging.captureWarnings(False)
        logging.captureWarnings(False)
        capture_worker.issue("restored")
        print("channels", repr(sink.getvalue()), repr(err.getvalue()))
    finally:
        sys.stderr = old_stderr
elif mode == "lazy-null":
    root = logging.getLogger()
    root.addHandler(stream)
    fallback_sink = io.StringIO()
    fallback = logging.StreamHandler(fallback_sink)
    old = logging.lastResort
    logging.lastResort = fallback
    try:
        print("initial", len(logger.handlers))
        logging.captureWarnings(True)
        print("captured", len(logger.handlers))
        warnings.simplefilter("ignore")
        warn("ignored")
        warnings.simplefilter("error")
        try:
            warn("error")
        except UserWarning as e:
            print("error", str(e), len(logger.handlers))
        warnings.simplefilter("always")
        logger.disabled = True
        warn("disabled")
        n = logger.handlers[0]
        print("disabled", len(logger.handlers), type(n) is logging.NullHandler, n.lock, repr(sink.getvalue()))
        logger.disabled = False
        warn("parent")
        logger.propagate = False
        warn("silent")
        print("found", len(logger.handlers), logger.handlers[0] is n, repr(sink.getvalue()), repr(fallback_sink.getvalue()))
        logging.captureWarnings(False)
    finally:
        logging.lastResort = old
elif mode == "context-record-first":
    logger.addHandler(stream)
    logger.propagate = False
    err = io.StringIO()
    sys.stderr = err
    try:
        with warnings.catch_warnings(record=True) as rows:
            warn("record-start")
            logging.captureWarnings(True)
            warn("logged-inside")
            show_records("record-start-only", rows)
        warn("default-after")
        logging.captureWarnings(True)
        warn("still-default")
        logging.captureWarnings(False)
        logging.captureWarnings(True)
        warn("logged-new")
        logging.captureWarnings(False)
        warn("default-final")
        print("channels", repr(sink.getvalue()), repr(err.getvalue()))
    finally:
        sys.stderr = old_stderr
elif mode == "context-capture-first":
    logger.addHandler(stream)
    logger.propagate = False
    err = io.StringIO()
    sys.stderr = err
    try:
        logging.captureWarnings(True)
        with warnings.catch_warnings(record=True) as rows:
            warn("recorded")
            logging.captureWarnings(False)
            warn("default-inside")
            show_records("both-recorded", rows)
        warn("restored-log")
        logging.captureWarnings(False)
        warn("false-noop")
        logging.captureWarnings(True)
        logging.captureWarnings(False)
        warn("still-log")
        print("channels", repr(sink.getvalue()), repr(err.getvalue()))
    finally:
        sys.stderr = old_stderr
elif mode == "context-non-record":
    logger.addHandler(stream)
    logger.propagate = False
    err = io.StringIO()
    sys.stderr = err
    try:
        logging.captureWarnings(True)
        with warnings.catch_warnings():
            logging.captureWarnings(False)
            warn("default-inside")
        warn("restored-log")
        logging.captureWarnings(False)
        warn("false-noop")
        print("channels", repr(sink.getvalue()), repr(err.getvalue()))
    finally:
        sys.stderr = old_stderr
elif mode == "stderr-none":
    logger.addHandler(stream)
    logger.propagate = False
    sys.stderr = None
    try:
        warn("default-suppressed")
        logging.captureWarnings(True)
        warn("logged-without-stderr")
        logging.captureWarnings(False)
        warn("restored-suppressed")
    finally:
        sys.stderr = old_stderr
    print("logged", repr(sink.getvalue()))
elif mode == "format-order":
    print("before", events, len(logger.handlers))
    logging.captureWarnings(True)
    logging.getLogger = get_logger
    logging.NullHandler = new_null
    logger.disabled = True
    try:
        warnings.warn(CountWarning(), stacklevel=1000000)
        print("disabled", events, len(logger.handlers))
        events.clear()
        warnings.simplefilter("ignore")
        warnings.warn(CountWarning(), stacklevel=1000000)
        print("ignore", events, len(logger.handlers))
        events.clear()
        warnings.simplefilter("error")
        try:
            warnings.warn(CountWarning(), stacklevel=1000000)
        except CountWarning:
            print("error", events, len(logger.handlers))
    finally:
        logging.getLogger = prior_get_logger
        logging.NullHandler = prior_null
        logging.captureWarnings(False)
elif mode == "rebind-getLogger":
    logger.addHandler(stream)
    logger.propagate = False
    logging.captureWarnings(True)
    logging.getLogger = get_logger
    try:
        warn("through-public-getter")
    finally:
        logging.getLogger = prior_get_logger
        logging.captureWarnings(False)
    print("getter", events, repr(sink.getvalue()))
elif mode == "rebind-nonempty":
    logger.addHandler(stream)
    logger.propagate = False
    logging.captureWarnings(True)
    logging.NullHandler = new_null
    try:
        warn("already-handler")
    finally:
        logging.NullHandler = prior_null
        logging.captureWarnings(False)
    print("not-called", events, repr(sink.getvalue()))
elif mode == "source-format":
    logger.addHandler(stream)
    logger.propagate = False
    err = io.StringIO()
    sys.stderr = err
    try:
        capture_worker.ordinary("default-source")
        print("default-source", repr(err.getvalue()))
        logging.captureWarnings(True)
        capture_worker.ordinary("capture-source")
        logging.captureWarnings(False)
        print("capture-source", repr(sink.getvalue()))
    finally:
        sys.stderr = old_stderr
elif mode == "public-hook":
    warnings.showwarning = hook
    warn("hook")
    logging.captureWarnings(True)
    warn("captured")
    logging.captureWarnings(False)
    warn("restored")
    print("public-hook", events, len(logger.handlers))
else:
    raise AssertionError(mode)

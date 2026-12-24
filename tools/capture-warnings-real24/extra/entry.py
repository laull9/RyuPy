import io
import logging
import sys
import warnings
import capture_worker

mode = sys.argv[1]
events = []
logger = logging.getLogger("py.warnings")
logger.propagate = False
sink = io.StringIO()
stream = logging.StreamHandler(sink)
stream.setFormatter(logging.Formatter("%(levelname)s|%(name)s|%(message)s"))
original_get_logger = logging.getLogger
original_null = logging.NullHandler
old_stderr = sys.stderr

class CountWarning(UserWarning):
    def __str__(self):
        events.append("format")
        return "counted"

class FailFormatWarning(UserWarning):
    def __str__(self):
        events.append("format")
        if len(events) > 1:
            raise RuntimeError("format failure")
        return "first"

class CaptureFlag:
    def __bool__(self):
        events.append("truth")
        return True

def replacement_getter(name=None):
    events.append("getter")
    return original_get_logger(name)

def replacement_null():
    events.append("null")
    return original_null()

def warn(value):
    capture_worker.issue(value)

warnings.simplefilter("always")
if mode == "canonical-format":
    logging.captureWarnings(True)
    logger.disabled = True
    try:
        warn(CountWarning())
        identity = logger.handlers[0]
        print("disabled", events, len(logger.handlers), type(identity) is logging.NullHandler)
        events.clear()
        warnings.simplefilter("ignore")
        warn(CountWarning())
        print("ignore", events, len(logger.handlers))
        events.clear()
        warnings.simplefilter("error")
        try:
            warn(CountWarning())
        except CountWarning:
            print("error", events, len(logger.handlers))
        print("same", logger.handlers[0] is identity)
    finally:
        logging.captureWarnings(False)
elif mode == "stderr-format":
    logger.addHandler(stream)
    sys.stderr = None
    try:
        warn(CountWarning())
        print("default", events)
        events.clear()
        logging.captureWarnings(True)
        warn(CountWarning())
        print("captured", events, repr(sink.getvalue()))
        logging.captureWarnings(False)
        events.clear()
        warn(CountWarning())
        print("restored", events)
    finally:
        sys.stderr = old_stderr
elif mode == "rebind-empty-null":
    logging.captureWarnings(True)
    logging.NullHandler = replacement_null
    try:
        try:
            warn(CountWarning())
        except NotImplementedError as error:
            print("guard", str(error), events, len(logger.handlers))
        else:
            print("actual callback", events, len(logger.handlers))
    finally:
        logging.NullHandler = original_null
    events.clear()
    warn(CountWarning())
    print("restored", events, len(logger.handlers), type(logger.handlers[0]) is original_null)
    logging.captureWarnings(False)
elif mode == "rebind-getter-recovery":
    logger.addHandler(stream)
    logging.captureWarnings(True)
    logging.getLogger = replacement_getter
    try:
        try:
            warn(CountWarning())
        except NotImplementedError as error:
            print("guard", str(error), events, repr(sink.getvalue()))
        else:
            print("actual callback", events, repr(sink.getvalue()))
    finally:
        logging.getLogger = original_get_logger
    events.clear()
    warn("restored")
    print("restored", events, repr(sink.getvalue()))
    logging.captureWarnings(False)
elif mode == "context-raise":
    logger.addHandler(stream)
    logging.captureWarnings(True)
    try:
        with warnings.catch_warnings(record=True) as rows:
            warn("recorded")
            raise ValueError("ordinary")
    except ValueError as error:
        print("ordinary", str(error), len(rows), str(rows[0].message))
    warn("restored")
    logging.captureWarnings(False)
    print("logged", repr(sink.getvalue()))
elif mode == "format-fails":
    logging.captureWarnings(True)
    try:
        try:
            warn(FailFormatWarning())
        except RuntimeError as error:
            print("format-failure", str(error), events, len(logger.handlers))
        warn("real next")
        print("next", len(logger.handlers), type(logger.handlers[0]) is original_null)
    finally:
        logging.captureWarnings(False)
elif mode == "unknown-capture-flag":
    try:
        logging.captureWarnings(CaptureFlag())
    except NotImplementedError as error:
        print("guard", str(error), events, len(logger.handlers))
    else:
        print("actual truth", events, len(logger.handlers))
    finally:
        logging.captureWarnings(False)
else:
    raise AssertionError(mode)

"""同一实际硬源图的 logging/warnings 独立协同；不实现或调用 captureWarnings。"""
from pathlib import Path
import runpy,sys

WORKER = """import logging
import warnings
logger = logging.getLogger('cooperate.worker')
def emit(text):
    warnings.warn(text, UserWarning)
    logger.warning('work %s', text)
"""

ENTRY = """import io
import logging
import warnings
import re
import warning_worker

parent = logging.getLogger('cooperate')
parent.setLevel(logging.WARNING)
parent.propagate = False
sink = io.StringIO()
formatter = logging.Formatter('%(levelname)s|%(name)s|%(message)s')
stream = logging.StreamHandler(sink)
stream.setFormatter(formatter)
parent.addHandler(stream)
logger = warning_worker.logger
quiet = logging.NullHandler()
logger.addHandler(quiet)
print('identities', logger is logging.getLogger('cooperate.worker'), logger.parent is parent,
      type(logger) is logging.Logger, type(quiet) is logging.NullHandler, isinstance(quiet, logging.Handler),
      type(stream) is logging.StreamHandler, type(formatter) is logging.Formatter,
      stream.formatter is formatter, logger.handlers[0] is quiet, parent.handlers[0] is stream)

with warnings.catch_warnings(record=True) as recorded:
    warnings.simplefilter('always')
    warnings.filterwarnings('ignore', message='drop[0-9]+', category=UserWarning, module='warning_worker')
    warning_worker.emit('DROP12')
    warning_worker.emit('visible')
    print('first', [str(item.message) for item in recorded], len(sink.getvalue().splitlines()))
    logger.propagate = False
    warning_worker.emit('quiet warning')
    print('quiet logger only', [str(item.message) for item in recorded], len(sink.getvalue().splitlines()))
    logger.propagate = True
    warnings.filterwarnings('error', '^fail')
    try:
        warning_worker.emit('fail gate')
    except UserWarning as error:
        print('warning error', str(error), type(error) is UserWarning, len(sink.getvalue().splitlines()))
    logger.warning('logging alone fail')
    re.purge()
    warnings.filterwarnings('ignore', 'drop[0-9]+', UserWarning, 'warning_worker', append=True)
    warning_worker.emit('DROP99')
    with warnings.catch_warnings(record=True) as inner:
        warnings.filterwarnings('always', 'drop')
        warning_worker.emit('DROP5')
        print('inner', [str(item.message) for item in inner], inner[0].category is UserWarning)
    warning_worker.emit('DROP6')
    print('outer', [str(item.message) for item in recorded],
          recorded[0].category is UserWarning, recorded[1].category is UserWarning)

print('log', sink.getvalue().splitlines())
logger.removeHandler(quiet)
print('close', quiet.close() is None, len(logger.handlers), parent.handlers[0] is stream)
"""

if __name__ == '__main__':
    cli, cp39, runtime_sha = sys.argv[1:]
    checker = runpy.run_path(str(Path(__file__).with_name('check.py')))
    checker['trial']('v35_warning_logging_coexistence',Path(cli),cp39,runtime_sha,{'warning_worker.py': WORKER},ENTRY)
    print('EXACT_V35_WARNING_LOGGING_COEXISTENCE', flush=True)
    # 原边界使用旧checker里的原source/labels，既不改CP预期也不授予全Handler或用户子类。
    for label, key in (('user_subclass','SUBCLASS'), ('unverified_guard','GUARD')):
        checker['trial'](label, Path(cli), cp39, runtime_sha, {}, checker[key])
    print('EXACT_V35_OLD_LOGGING_GUARDS', flush=True)

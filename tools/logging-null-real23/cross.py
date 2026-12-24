"""实际新旧原生身份同一进程交叉；复用已验真 OneFile/PE provenance，不改原8场景。"""
from pathlib import Path
import runpy,sys

SOURCE = """import io
import logging
import sys

real = int.real
ratio = float.as_integer_ratio
getter = real.__get__
print('primitive descriptor', type(real).__name__, real.__class__ is type(real), bool.real is real,
      real.__objclass__ is int, type(getter).__name__, getter.__self__ is real, getter(17, int))
print('primitive method', type(ratio).__name__, ratio.__class__ is type(ratio),
      ratio.__objclass__ is float, ratio(0.5))

print('standard text', type(sys.stdout) is io.TextIOWrapper,
      sys.stdout.__class__ is type(sys.stdout))
with open('proof text.txt', 'w', encoding='utf-8') as text:
    print('file text', type(text) is io.TextIOWrapper, text.__class__ is type(text))
    text.write('原始')
with open('proof text.txt', 'r', encoding='utf-8') as text:
    print('file result', text.read())

sink = io.StringIO()
formatter = logging.Formatter('%(levelname)s|%(name)s|%(message)s')
stream = logging.StreamHandler(sink)
stream.setFormatter(formatter)
logger = logging.getLogger('identity.scope')
logger.setLevel(logging.INFO)
logger.propagate = False
logger.addHandler(stream)
print('formatter', type(formatter) is logging.Formatter, formatter.__class__ is type(formatter),
      stream.formatter is formatter)
print('stream/root', type(stream) is logging.StreamHandler, type(logging.root) is logging.RootLogger,
      type(logging.lastResort) is logging._StderrHandler, logging.lastResort.stream is sys.stderr)
logger.info('before %s', 'x')
silent = logging.NullHandler()
logger.addHandler(silent)
print('new family', type(silent) is logging.NullHandler, silent.__class__ is logging.NullHandler,
      isinstance(silent, logging.Handler), isinstance(stream, logging.Handler),
      isinstance(logger, logging.Filterer), logging.getLogger('identity.scope') is logger,
      logger.handlers[0] is stream, logger.handlers[1] is silent)
logger.warning('after %s','y')
print('messages', sink.getvalue().splitlines())
"""

if __name__ == '__main__':
    cli, cp39, runtime_sha = sys.argv[1:]
    checker = runpy.run_path(str(Path(__file__).with_name('check.py')))
    checker['trial']('identity_cross', Path(cli), cp39, runtime_sha, {}, SOURCE)
    print('EXACT_V34_LOGGING_IDENTITY_CROSS', flush=True)

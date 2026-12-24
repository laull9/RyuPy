"""独立兼容范围正控，不改或重跑既有 Formatter.__class__ 历史负控。"""
from pathlib import Path
import runpy,sys

SOURCE = """import io
import logging
import sys

descriptor = int.real
method = float.as_integer_ratio
protocol = descriptor.__get__
print('numbers before', type(descriptor).__name__, bool.real is descriptor,
      descriptor.__objclass__ is int, type(protocol).__name__, protocol.__self__ is descriptor,
      protocol(23, int), type(method).__name__, method.__objclass__ is float, method(0.5))
print('text before', type(sys.stdout) is io.TextIOWrapper, sys.stdout.__class__ is type(sys.stdout))
formatter = logging.Formatter('%(levelname)s|%(name)s|%(message)s')
sink = io.StringIO()
writer = logging.StreamHandler(sink)
writer.setFormatter(formatter)
root_logger = logging.getLogger('identity.combined')
root_logger.setLevel(logging.INFO)
root_logger.propagate = False
root_logger.addHandler(writer)
print('formatter type', type(formatter) is logging.Formatter, writer.formatter is formatter)
print('stream root', type(writer) is logging.StreamHandler, writer.__class__ is logging.StreamHandler,
      type(logging.root) is logging.RootLogger, type(logging.lastResort) is logging._StderrHandler,
      logging.lastResort.stream is sys.stderr)
root_logger.info('ordinary %s', 'before')
muted = logging.NullHandler()
root_logger.addHandler(muted)
print('handler identity', root_logger is logging.getLogger('identity.combined'),
      root_logger.handlers[0] is writer, root_logger.handlers[1] is muted,
      type(muted) is logging.NullHandler, muted.__class__ is logging.NullHandler,
      isinstance(muted, logging.Handler), isinstance(writer, logging.Handler),
      isinstance(root_logger, logging.Filterer), muted.lock is None)
root_logger.warning('with silence %s', 'attached')
root_logger.removeHandler(writer)
class NoFormat:
    def __str__(self):
        raise RuntimeError('unexpected formatting')
root_logger.error(NoFormat())
root_logger.addHandler(writer)
root_logger.removeHandler(muted)
root_logger.warning('ordinary %s', 'after')
print('messages', sink.getvalue().splitlines(), len(root_logger.handlers))
print('numbers after', int.real is descriptor, descriptor.__class__ is type(descriptor),
      float.as_integer_ratio is method, method.__class__ is type(method),
      protocol.__class__ is type(protocol), protocol(31, int))
with open('combined text.txt','w',encoding='utf-8') as text:
    print('text file', type(text) is io.TextIOWrapper, text.__class__ is type(text))
    text.write('原始 data')
with open('combined text.txt','r',encoding='utf-8') as text:
    print('text value', text.read())
"""

if __name__ == '__main__':
    cli, cp39, runtime_sha = sys.argv[1:]
    checker = runpy.run_path(str(Path(__file__).with_name('check.py')))
    checker['trial']('v34_compatible_identity_cross', Path(cli), cp39, runtime_sha, {}, SOURCE)
    print('EXACT_V34_COMPATIBLE_IDENTITY_CROSS', flush=True)

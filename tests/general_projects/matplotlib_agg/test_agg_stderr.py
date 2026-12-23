import os
from pathlib import Path
import unittest

from agg_stderr import MESSAGE, matching_stderr


class AggWarningTests(unittest.TestCase):
    def test_only_exact_relocation_of_known_warning(self):
        path = Path('private root/inputs/stock_prices.py')
        oracle = os.fsencode(path) + b':101: ' + MESSAGE + b'\n  plt.show()\n'
        built = b'sys:1: ' + MESSAGE + b'\n'
        self.assertTrue(matching_stderr(b'', b'', path))
        self.assertTrue(matching_stderr(built, oracle, path, macos=True))
        self.assertTrue(matching_stderr(built.replace(b'\n', b'\r\n'),
                                        oracle.replace(b'\n', b'\r\n'), path, windows=True))
        for a, e in [
            (b'', oracle), (built, b''), (built + b'warning\n', oracle),
            (built, oracle + b'warning\n'), (built.replace(b'sys:1:', b'sys:2:'), oracle),
            (built, oracle.replace(b':101:', b':100:')),
            (built, oracle.replace(b'stock_prices.py', b'other.py')),
            (built.replace(b'UserWarning', b'RuntimeWarning'), oracle),
        ]:
            self.assertFalse(matching_stderr(a, e, path, macos=True))
        self.assertFalse(matching_stderr(built, oracle, path))


if __name__ == '__main__':
    unittest.main()

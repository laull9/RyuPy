# Linux 受控终端：只在临时 B 比较标准流；stderr 为观测通道，不写 PTY。
import os
import shutil
import sys

size = shutil.get_terminal_size(fallback=(91, 37))
plain = size[:]
other = os.terminal_size((size[0], size[-1]))
assert type(size) is os.terminal_size
assert isinstance(size, tuple) and issubclass(os.terminal_size, tuple)
assert type(plain) is tuple and len(size) == 2 and plain == size
assert size.columns == size[0] and size.lines == size[-1]
assert other == size and other is not size
assert sys.__stdout__.fileno() == 1
sys.stderr.write(repr(size) + "\n")
sys.stderr.write(repr((size.columns, size.lines, plain)) + "\n")

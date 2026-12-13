# 仅在叶子调用目标发行的内建 sys；不依赖项目名或本机文件路径规则。
import sys
from ledger import offset


def total(values):
    return (sum(values) + offset, sys.getdefaultencoding())

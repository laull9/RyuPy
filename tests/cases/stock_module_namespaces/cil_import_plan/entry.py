# 外部包只出现在独立的 -I 根；入口和业务体都应在同一次链接中出现。
from ledger.rollup import total

print(total([7, 11, 13]))

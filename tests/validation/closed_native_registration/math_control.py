# 通用闭源数值/原生标量能力控制，不是第三方复杂项目支持声明。
import math
total = 0.0
for i in range(1, 10):
    total += math.sqrt(i * i)
print(total, math.floor(math.pi), math.isfinite(total))

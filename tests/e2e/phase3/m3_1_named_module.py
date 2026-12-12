# 模块级推导式把海象目标写入外层槽；每次从未绑定状态开始。
print({(y := x) for x in [1]})
print(y)
del y
print({x: (y := x) for x in [1]})
print(y)
del y
print([(y := x) for x in [1]])
print(y)

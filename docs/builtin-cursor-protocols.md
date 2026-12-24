# 实际内建游标的类级 ABC 关系

默认运行时已让真实游标值满足 `collections.abc.Iterable` 与 `Iterator`。对于已验证的
内建容器游标和密闭 range、set、dict-layout、enumerate、zip 游标，本切让
`issubclass(type(cursor), Iterable/Iterator)` 使用同一实际载体关联的驻留类型对象。
普通同名用户类、未认证宿主类型、外来对象不由短名获得新关系。既有用户迭代协议、
虚拟注册、ABC 缓存、其他原生迭代器和构造/推进热路径保持不变。

此切只纠正已验证游标的类级关系，不改旧游标名称和不同载体的类型身份。
可变 set 与 frozenset 目前仍有不同类型对象，range 的宽窄游标当前仍共享类型，
CPython 3.9/3.12 对 ASCII 字符串游标的不同类型身份也尚未实现；超过有符号
64 位范围的 range 参数仍不支持。str 派生容器本身的 ABC 关系是独立边界。

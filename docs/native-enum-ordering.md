# 直接普通 Enum 的排序方法

只扩展已有认证的原生普通 `Enum` 直接子类中的普通同步方法
`__lt__`、`__le__`、`__gt__`、`__ge__`。它们在类体真实顺序生成和绑定，
不计入成员，不改变既有 `EnumCreate`/`EnumFinalize`、别名、身份及值查找。
运行时必须同时找到真实 ClassInfo/MemberInfo，不能凭名字或普通对象布局推断身份。

排序表达式与 `operator` 使用既有普通富比较原始值协议，左槽和反射右槽按真实对象执行，
只有布尔出口才转真值；`NotImplemented` 继续反射，双方缺席或拒绝时抛 TypeError。
现有无覆盖 Enum、相等/哈希协议和 Flag 的专用路径不作推广。
普通已支持布局、标量及真实直接普通 Enum 之间的自定义排序是本切范围；
当实际自定义排序涉及尚未验证的特殊布局、如 Flag/切片/特殊实例时保持明确拒绝，
不先执行用户方法后误转布尔。已有 foreign 以及特殊布局的专用入口未更改。
不支持自定义 equality/hash、动态元类、构造钩子、方法装饰或类发布后覆写 Enum 钩子。

回归使用 `m3_7_enum_ordering.py`、`m3_7_enum_ordering_values.py` 及运行时真实成员测试；
固定 Python 版本差分以及真实删除输入搬迁 Linux x64 OneFile 独立验证。
这不是完整 Enum API、第三方整包或性能宣称。

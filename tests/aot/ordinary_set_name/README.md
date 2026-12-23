# 显式普通根类 __set_name__ 冷生命周期

仅 `native-ordinary-set-name` 构建识别真实模块公开槽的无基、无装饰、无类 cell、
无注解普通根类。含非字面量潜在描述符值时预留公开 ModuleVar；不推断 factory
返回对象，不按第三方名选择。真正类对象在旧普通终结后完成 namespace，
其 own 字典快照按实际顺序消费；每个对象的真实完成的普通描述符类型重新查
已登记真实代码来源、无 super 的普通 PyFunction，并绑定实际 descriptor、owner 和 name。
回调新增/替代/删除类成员不改原待命名列表。公开名和内部 class 全局在全部
回调成功之后写入；失败保留旧公开绑定和已逃逸的原 class 实体。

只允许单纯 __set_name__ 用户函数，不扩大任意 callable、自定义数据描述符、
class cell、原生 property 或缓存属性混合/专用 slot、foreign、typed、metaclass、C3 或反射字典布局。
真实原异常追加 3.12 note，失败时 note 自身的真实异常 context 是原异常。
CP3.9 的 RuntimeError 包装是不同版本语义，独立对照，不声称同样支持。
默认 GuardCellDescriptors、缓存属性命名、普通类路径与业务 CIL 执行权限保留。
未验证普通描述符其它读写、异常报告 note 格式化，不改默认或宣称完整 hook 支持。

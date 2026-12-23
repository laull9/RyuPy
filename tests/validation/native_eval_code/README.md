仅在 native-compile-units 产品既实际登记了合格的 exec-mode compile 正文，又有真实 eval 名称读取时，才发布原生 eval 对象。它只接收 RyuPy 已铸造的不可公开构造的根代码对象和显式原生字典，不根据源码、名字、属性或可写模块元数据选择方法。复用命名代码的委托、常量池、root frame；正常返回 None。业务不经 CPython。

有精确调用帧时缺失的 __builtins__ 按实际 caller 填入。Legacy 没有捕获证明时要求字典本来就含 __builtins__；即使与调用方是同一 globals，显式 eval(code, g) 也在实际调用时读取 g 中已重绑的新 builtins，两版 CPython 均与隐式 exec(string) 的合同分开验证。未知运行期文本、eval-mode/single-mode 编译、普通函数的 __code__、自定义映射、关键字和隐式 globals 均不在本能力内。非预期的重绑定 callable 保留普通调用约定。

physical_old.py 通过真正可发布的旧程序呈现缺少 builtin 的运行时边界。entry.py 和 refusals.py 是独立的跨模块 CPython 对照；boundary.py 补充准入后的删除/遮蔽/拒绝，audit.py 仅读实际 ILC 输入，不执行程序集。

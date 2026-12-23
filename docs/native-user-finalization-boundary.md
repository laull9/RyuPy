# 原生用户析构边界及推进条件（实验，不晋升）

基线为 `5f4450602019ec7c9a70d060afc4cccc9560ecf1`。本文不允许新类声明，也不加入
析构处理器或 CPython 回退。D001 允许垃圾回收与最后一个引用释放之间的时间不同，但不
应把“到某观察点尚未运行”“已正确实现复活/异常报告”与“静默不运行”混称为支持。
通用用户 `__del__` 协议尚未实现。需要确定性资源释放时使用 `with`、`finally` 或
`close()`，不要依赖退出或解释器选择。

## 实现现状与可重放探针

- [普通实例](../runtime/RyuPy.Runtime/PyClasses.cs) 及 [类访问与方法绑定](../runtime/RyuPy.Runtime/PyObject.cs)
  可执行显式用户函数。手动调用是普通调用：可重复、可返回任意值或正常抛错，不消费
  自动回收的一次性执行资格。其普通类路径没有根据 Python 非可达性投递用户析构的接线。
- [真实文本流](../runtime/RyuPy.Runtime/PyUtf8Buffer.cs) 由 `close/detach` 处理当前
  的真实 owner；[子类布局](../runtime/RyuPy.Runtime/PyUtf8BufferSubclass.cs) 在发布前
  明确拒绝自定义 `__del__`。不能据此声称任意流子类支持，也不能因某个包析构代码看似
  简单就省略其行为。在外部持有的 buffer 上，是否已关闭是语义差别而非内存清理细节。
- [FinishExit](../runtime/RyuPy.Runtime/BuiltinsPrintTarget.cs) 执行 [atexit](../runtime/RyuPy.Runtime/PyAtexit.cs)
  注册表并刷新标准流。注册记录强持有 callable 及参数；用注册表保活所有实例会让不可达
  对象永远达不到回收门，并把显式退出与对象析构的顺序混淆。它的错误文案不是析构的
  unraisable 报告。[sys](../runtime/RyuPy.Runtime/PySystem.cs) 明确拒绝替换
  `sys.unraisablehook`；不能接受 hook 却不调它。[provider 生命周期](cpython-provider.md)
  的拥有者租约 / decref 队列属于跨堆桥，不拥有纯 CIL 实例，不得拿它执行用户函数。
- [测试输入](../tests/aot/native_lifecycle_boundary/) 分四个真实应用进程：
  两次显式析构与额外自动调用、资源及失败初始化、类发布前拒绝与原名保留、显式异常 /
  自动异常及 hook 身份。另有只供 CP 的自环 + weakref + 复活后再回收，不把 RyuPy
  缺少 `gc.collect` 的结果记为循环收集验证。每个 CP 输入在 3.9.25/3.12.13 同次
  比较。真实 RyuPy 进程分双 PIC JIT、源删除搬迁 Linux x64 OneFile；差异本身才是
  这组非晋升测试的预期结果。无固定项目晋升、无计时测试。

## 安全设计门（非已实现功能）

1. **所有权和可达性。** 只在明确认证的本地执行域与物理实例布局开放，注册只有可回收的
   实例状态，不把实例或其类闭包永久放入强根表。CLR 的回收通知可以向实例所属执行域
   的线程安全 pending 队列转交一次强所有权；绝不在 CLR 终结线程运行 CIL 用户代码、
   抛用户异常、刷新任意 I/O 或进入 libpython。挂起队列的引用保活同一真实接收者及
   成员直至合法调度。须测非循环、对象互持、自环、可达对象不入队及非 finalizable
   对象没有新增成本。CWT/弱引用指向活体本身不等价于支持复活。
2. **自动与手动分轨。** 自动状态 `eligible → queued → running → finalized` 要在真正
   调用前原子标记，异常也不得再被自动调用。手动 `obj.__del__()` 不改变这个状态；
   即使已手动调用，自动通道仍有一次机会。复活后用户获得同一对象，字段、方法与流
   owner 不得被提前清空。不得将所有对象映射成独立代理，也不能在调用用户析构后不分
   情况总是调用基类 close：子类可能选择不调它。析构在运行期间替换 class slot、异常
   后复活、weakref 回调 / 循环顺序需独立对照；未证明的形状要在发布前拒绝。
3. **安全点与退出。** 分配通知与执行间必须有已授权 *owner* 执行域的显式安全点；为每轮
   设置预算并处理嵌套调用、跨域对象、关闭中的域、异常恢复、长时间不经过安全点的程序。
   不能借一个全局静态队列在另一解释器/线程执行。实现 `gc.collect` 时才可对显式收集
   后的可观察语义作承诺，不应以循环 Collect/WaitForPendingFinalizers 美化成功率。
   域已关闭或宿主崩溃的策略应明文说明，不能承诺所有退出情况下都执行。
4. **异常与资源。** 默认/自定义 unraisable 需要真实函数、异常类型、值、traceback 与
   err_msg 的所有权；保存及恢复调用者异常上下文；坏 hook 不递归、不改进程原退出码。
   处理未初始化、部分初始化、closed/detached 的真实资源，显式 close 仍应幂等。
   不自动替用户猜测 close 还是 detach；析构可能复活、保存别名或自行决定不关闭。
5. **推广门。** 先过上述独立正负例、复活后再回收、不可达资源、异常/注册表所有权以及
   真 JIT/NativeAOT 与跨执行域收尾，再考虑专门的实验开关。固定包只能作回归，不能决定
   哪个类可以绕过拒绝。保留 [兼容性 D001](compatibility.md) 对时间与外部资源的边界。

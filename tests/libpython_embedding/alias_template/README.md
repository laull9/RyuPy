# 模块级无参数类型别名：原版 CPython 固定模板机械门

仅研究对照，不连产品 shim、CLR 或编译器，不改变 E0100。仓库根执行：

```sh
"$PY312" -IBS tests/libpython_embedding/alias_template/run.py
"$PY313" -IBS tests/libpython_embedding/alias_template/run.py
```

使用常规 GIL 的 CPython 3.12.13、3.13.3 和对应头文件，以及 C11 编译器。
Linux x64 已实测；macOS 构建参数仍待实测。全部构建与改写只在仓库外临时目录。

- 原样运行 [pep695_alias](../../cases/stock_module_namespaces/pep695_alias/entry.py)，
  再在临时副本将七处模块级无参数别名改成机械门调用。仅测试驱动的无参 Python
  函数计算原 RHS，C 扩展用无参原生函数包装它。这不是 CIL 执行或原项目通过。
- 头文件只编译固定工厂，不执行整个工厂定义所在的模块；取编译产物中的函数 code，
  核实常量结构后用公开 code.replace 设置别名文字、内层求值器名字、文件和首行，
  用真实 D 创建工厂。原生 thunk 由闭包捕获，不向 D 添加临时键。
  普通 TypeAliasType(name, thunk) 不会调用 thunk，不能代替 type 语句。
- 核对同次对照的完整输出和异常、别名真实身份及重试，另验同名临时键不变、Unicode
  来源与 traceback、六个参数负例，以及真实 audit 拒绝编译和两次 code.replace。
  三处拒绝均检查测试目标的弱引用释放，拒绝后可再次构造。
- 此门不证明固定模板对用户不可观察：求值器有闭包，编译和 code.replace 有审计事件。
  不对泛型、类/函数作用域、完整帧/列位置、闭包逃逸或解释器关闭作保证。产品接入前
  仍需绑定来源/阶段、精确定义点环境、持久可重试的 CIL thunk 所有权与关闭回收；
  不能复用返回即失效的 call carrier，也不能把此处的 Python 转调作为业务实现。

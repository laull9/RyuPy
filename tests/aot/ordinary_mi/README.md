# 普通 MI/C3 有限同源门

固定 CPython 3.12.13 与 .NET SDK 10.0.403，同一 HEAD 新构建 CLI/Runtime。四份已核支持源各 CP 一次、普通 Legacy JIT PIC=1/0 各一次；stdout 原黄金及空 stderr 均严格匹配。源文件在仓库内，构建前后全 Git blob/mode 核验；原业务 PE、工具及每次 argv/完整双流/退出码失败也上传。耗时只作诊断，不是性能基准。

原三份完整源与历史 CP 黄金独立保留：`original_positive` 的 instance.__dict__ 是 JIT AttributeError（保原部分输出），`original_failures` 类体直接 raise 为编译 E0100，`original_publication` 的 Legacy globals 为编译 E0100。它们始终 product_pass=false，不计支持用例通过。检查器可以确认预期边界而成功，但 `overall_compatibility=false`，不称原项目或全部类体系完成。

新 MI NativeAOT 在发射前拒绝，并要求无任何输出 DLL；不拿旧 AOT 成功证明新 MI AOT。native 布局/元类/结构变更/跨模块未知单基 MI/词法 MI 的精确保护以本轮生产 Rust/C# 测试为准，未新增未经运行确认的业务负例阶段。class-body traceback 缺帧未修，完整 Click 未验。

主 CI 精确标题 `validation: ordinary-mi-c3-001` 同时选择本独立门、旧默认/显式 AOT 和 metadata 旧无 resources 真实红。双 fullcheck、固定20、S1/ABI不依赖本门，任何失败不会豁免保护。公开冷 ABI 本轮仅新增 PrepareOrdinaryMiClass，精确逐签许可由原S1门维护，不由本脚本猜计数。

本地纯检查：`python3 -B -m unittest discover -s tests/aot/ordinary_mi -p 'test_*.py'`。纯模型不运行产品、不代表 Native 支持。

固定20按同HEAD逐项目记录，原通过项目继续保护；新NI可改变失败阶段，不硬编码总通过/拒绝计数，也不声称项目增加。

## 动态单基的旧 Native 能力与实际 MI 拒绝

同一 job 追加 `runtime-single-base-native`，不替换四个 MI JIT 图、原红例或
已知 MI 发射前拒绝。独立的两份小图都先核固定 CP3.12.13 黄金、实际 PE 调用
`PrepareRuntimeDerivedClass` 的数量/签名，再运行双 PIC JIT。

- `ordinary`：真实源码再导出、模块属性基、继承 `super()` 及 str/list/dict
  别名。真实 Native 原位/搬迁都必须成功，输出逐字节符合 CP。
- `mi_rejected`：实际 Sequence 基经普通变量槽进入新准备入口，CP/JIT 成功；
  Native 原位/搬迁都必须 exit1、空 stdout、精确动态码能力 NI。它不是
  发射前拒绝，更不是 MI Native 支持。

每次 Native 发布限600秒，复用已有40分钟step/55分钟job预算，不增加工作流
选择开关。两ELF在执行前保完整dist归档、manifest文件身份与managed/runtime
输入摘要；执行时隐藏本门源码副本、清空继承环境，并核搬迁前后dist不变。
obj/bin发布中间缓存不上传，必要SDK输入/原流及真实dist归档保留。检查器纯测试
通过、内部false能力参数或本地JIT都不能替代同提交hosted真实Native验收。

## 跨模块菱形：导入值与执行所有权

显式 `native-linked-diamond` 区分两种情况：基表达式已从当前模块执行取得真实、已完成的类后，原模块公开槽重绑不会改变这个对象或其已冻结的祖先；若导入发生在重绑之后而取到其他对象，则仍不在原发布合同内。来源模块失败重试后，旧执行提交的类也不具有新执行的权限。`linked_controls.py` 分开检查这两类重绑、传递祖先和失败重试。此项不默认启用跨模块多继承，不覆盖特殊布局、开放类图或整个第三方包。

默认纯 NativeAOT 另外接受四个不同的硬源码模块构成的普通菱形：类体可用文档、pass、普通方法及源序可证的类域存储：标量字面值、普通字段的前值和已发布的普通方法别名。保持隐式字典布局，稳定有序 from 绑定，方法声明不含注解或动态默认值。
注册、当前模块执行、冻结真实基类、失败后重新导入仍由运行时核验。入口模块、软候选、
provider、专用布局、装饰方法、有副作用的右值和未证实名字不属于这项资格；JIT 不因本次默认 AOT 资格改变。

## 默认普通菱形：读取真实方法装饰器

仅当四硬源普通类图及当前执行的类体已经取得所有权时，单个裸名 `@property`、
`@classmethod`、`@staticmethod` 或其稳定的 `from builtins import ... as alias`
才是候选。**资格不是身份**：在每个 `def` 位置先从本类原始有序绑定、实际持有模块和
原生默认内建字典查值，再与规范对象逐一比引用。真正调用保存的可调用对象，不按名字
选择包装器。即便名字叫 staticmethod，如果实际是规范 classmethod，行为也随真实值。
未完成类、冒名对象、自定义或不明内建字典不因此获得能力。自定义同名函数不会作为
规范内建调用；未知表达式、堆叠装饰器、私有名改写和定义期动态默认值仍明确不支持。
结束类体即失效；假如未选择此机制，程序不因此携带新的 CLR 方法引用或改变既有 JIT。

`descriptor_controls.py` 的两个解释器基准分开保存：主动替换模块 `__builtins__` 的
一例在 CPython 3.9.25 与 3.12.13 确实有不同的定义期输出，不能合并成同一个黄金。

### 同一流程中的原生标准库缓存描述符

模块直属绝对导入 `from functools import cached_property [as alias]` 可以提供另一个候选名字。
在可选的严格普通菱形中，只有该位置取得已有原生类型实物时才会调用它；同名用户工厂不获得权限。
缓存沿用原生描述符与每个实例自己的字典，并由原有类终结过程给该描述符命名。换序的菱形、
首次失败后重试、实际缓存 None、外部覆盖和删除以及类创建后给描述符取别名均有独立对照。
类体中同一缓存描述符的两个名字仍不支持，因为 3.9.25 与 3.12.13 的命名失败异常不同；
不推断跨版本锁或线程行为，也不支持任意用户描述符。

### 普通类体的外层名字值

四个硬源码构成的默认普通菱形中，`field = public_name` 可从先前的稳定 `from` 绑定、
或经静态识别的内建拼写读取真实值。按源顺序查本类当前字典、当前所有者模块和
真实的默认 builtins，而不是静态选内建操作。仅原生注册表里的真实内建类型/函数、
已列明的不可变标量和 None 可以写入；实例自身遮蔽/删除、类创建后的模块重绑不
改写原绑定。编译 def 与以函数外壳表示的原生库函数本次均不签发；其他类实例、未知描述符、自定义 builtins 与调用表达式不会由此取得能力。
此项不处理通用 `__set_name__`，不允许导入前读取尚未证明的名字，也不改变 JIT 默认路径。

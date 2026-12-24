# 普通链接类域的外部内建容器值

九份正回归位于 `tests/cases/ordinary_mi_container_capture/`，实际来源 `initial.py`
与接收类定义 `use.py` 相互独立，并有两个真实硬源根和实际继承的 Child。
没有改成单文件或复制容器：实际类字段、类体别名、继承、实例属性读取均共享被捕获对象；
模块槽/类槽后置改绑保留捕获时引用。对象列表、数值列表、字典、普通元组、set、frozenset、
含真实用户描述符对象但未触发绑定的列表，以及捕获前/后的真实模块改绑分别验证。
原标量、规范 builtin list 类型对象与缺失 import 处理仍按旧行为。

`linked_container_controls.py::graph(case)` 返回精确源码文件（含 .py 后缀）。
对实际文件使用默认 `ryupy --native run entry.py` 及
`ryupy --native build entry.py --onefile -o out`，对类图用例校验实际 PE 的四个
`@linked:@live` 计划/真实 `CaptureLinkedNamespaceValue('key')`，实际 ILC 输入/runtime SHA、
仅迁移实际 OneFile 并删除源码与构建目录、独立空目录执行与双 loader。
CPython 3.9.25、3.12.13 均按原程序运行。

- 直接普通用户对象、自定义描述符、list/dict 子类、namedtuple、URL 解析结果、
  BytesIO、同名用户 list 值/类：仍真实产生原类域捕获拒绝（非 CP 等价）。
  直接自定义描述符在旧 JIT 也明确拒绝；容器内部同类对象不因此变成类域描述符。
- `carrier_mutation`、`carrier_mutation_linked`：五个实际内建载体的类身份及
  规范类型不可通过 `__class__`/`__get__` 属性写改变，不触发用户回调；
  native 保留旧 AttributeError，而 CP 抛 TypeError。不能把类型差分记作字节等价。
- `public_rebind`：公开 builtins 模块写入仍在实际类域捕获前拒绝。
  原始 CP 可执行，旧/新 JIT 与搬迁 NativeAOT 均原 NotImplementedError，故非 CP 等价。
  原专项中该样例被错误预设为 CP 成功，保留原红和单项补证；不为它开放 builtin 模块改绑。
- 从无真实 pending class/source 的托管调用仍拒，见 PyLinkedContainerCaptureTests。

原实物：51574496024（旧16诊断）、51576822141（新实物与旧对照，原
public_rebind oracle 红保留）、51578324469（同一原源码真实 AOT 旧拒补证）。
此切片不做第三方包适配，不授予动态类定义、未知容器/类/描述符、provider/外部对象或其他
捕获入口权限，不声称固定项目矩阵或性能提升。

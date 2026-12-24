# 普通链接类的 setter helper 与混合字典边界

`setter_dictionary_controls.py::graph(case)` 返回逐字实际源码。只用默认
`ryupy --native run entry.py` 与 `ryupy --native build entry.py --onefile -o out`，
先对 CPython 3.9.25/3.12.13 做逐字 stdout/exit oracle，再核真实 PE 的冷 ABI、实际 ILC
输入、RYUPYOF1 payload；移除原源码和构建目录，只搬迁 launcher，并独立双 loader 检查。
新能力不执行 CPython 业务代码，不改热查找，不依赖第三方包名。

正回归在 `tests/e2e/phase3/m3_14_ordinary_mi_setter_*.py` 与
`tests/cases/ordinary_mi_setter_dictionary/`：同源 Entry DAG、硬源码 DAG、独立硬源深图，
setter-only 描述符的同一类局部原始别名、多实例/真实缓存字典、异常/失效/删除和合法重绑，以及实际不同接收类 Root/Left 各用同一前序 helper、
定义完成后外部确切同名槽重绑仍保留已捕获原 descriptor 与共同字典。
非链接 root/single/delete 仍用旧合同，实际 PE 没有新 helper MemberRef。
新增冷 ABI 精确为
`PublishLinkedSetterHelper(object,string,string)->void` / `ConstructLinkedSetterValue(object,string,string)->object`。
实际 MemberRef 与匹配的 ILC Runtime MethodDef 的签名分别
`0003011c0e0e`、`00031c1c0e0e`。
真实编译器 MIR 后置检查已有八个实际变异负例：错误导出槽、错误token、不同接收者、
过早/重复发布、颠倒构造顺序、破坏原始类命名空间读取、接收者提前公开。

明确限制（不计作 CP 等价）：

- `descriptor_hard_dag` 纯 setter-only、`setter_effect_ctor` 初始用户构造、
  同名静态重绑 `setter_shadow`、未知 `__get__`、显式 slots、special native base、
  导入异源 helper 仍静态 E0100，无 PE/ILC/launcher。仅有继承缓存而未拥有当前真实缓存候选的
  helper 构造也没有认证。
- `mixed_late`：合法真实 `__set__` 函数改绑先成功；添加 helper 的 `__get__` 后，
  暖读/调用、保存bound、写、新构造、保存的规范缓存直接读取与原始字段读取七路拒绝。
  删除污染后恢复原缓存/字典及真实新构造。 `mixed_parent_late` 同样验证
  普通父后置 metadata `__slots__=()` 的七路拒绝与删除恢复；CP 接受这些变更，不等价。
- `setter_reflected`：实际两类的各自布局不能联用独立混合与反射字典凭据；
  NativeAOT 真构建且搬迁后在派生接点保既有精确链接拒绝。
- `cold_hook`、`cold_ctor`：helper 已成功公开，真实变更 `__get__` 或
  `__init__` 后打印 pre-constructor，再由新冷收据明确拒绝，不执行未知用户构造。
- `external_rebind`：在实际接收类构造前，外部同名对象真实改变当前模块公开槽，
  输出 `before False\nafter True` 后由新冷收据拒绝，不因同名授予来源。
- `failed_generation`：真实第一次失败，实际注册 `RegisterCallableRetrySourceLocated`，
  第二次导入首先命中既有 failed-static-callable-ownership 守卫；实际未执行旧对象重装。
  只证明旧失败代上游权限保留，不声称新 helper stale receipt 消费已被运行。

历史原始门：51584604487（旧诊断）、51589685543（r2 3新正和2旧正完整物理）、
51591174457（2 managed 真实通过，Rust过滤器零测试及clippy红保留）、
51591972908（真实编译器八变异及严格lint通过）、
51592546581（r5新核心/边界；失败代要求错误的旧重装前缀红保留）、
51592749633（r5纯setter从静拒误进入真实运行拒，产品HOLD）、
51593544360（r6格式前置红）、
51593854721（r7恢复纯setter旧静拒、真实两代表正例、owner/late完整实际物理）、
51594839191（同一真实 helper 一次发布、两个实际 @live receiver，各构造一次、外部重绑后
原捕获对象与共同缓存保持；双CP/JIT/删源搬迁双loader逐字等价）。
暂不声称完整 class descriptor/update/metaclass 或任意第三方项目支持，不声称性能提升。

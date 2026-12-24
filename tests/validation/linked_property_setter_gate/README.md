# 普通链接类有序 property setter 的精确实物门

本目录的 cases.json / check.py / common.py 与专项真实载体 `787695a20b5c5e49d6e2df6464efb72688072fb9`
逐字一致。仅用真实默认 `ryupy --native` 的 JIT 与 AOT 构建，CPython 3.9.25 /
3.12.13 为 oracle，实际 PE、Runtime MethodDef、ILC 输入、OneFile payload 与实际发布
ELF 逐核，删除原目录仅搬迁 launcher 并独立双 loader（无 libpython/CoreCLR 动态加载）。
在产品仓库根、匹配 CLI Runtime 构建与 SDK 10.0.404 下，调用
`CP312 -IBS tests/validation/linked_property_setter_gate/check.py CLI CP39 RUNTIME_SHA exact CASE`；
需要真实 `RUNNER_TEMP`、项目锁定的本地 NuGet feed 等原生先决条件。仅复制 checker
不构成实物证据。

- 三个新正例：原 Entry / hard DAG 和独立四硬源 repeat_hard。实际同类原始 property、
  重复 setter 三代真实对象、同一 getter/旧 alias 的 setter 身份、旧只读 alias、
  实际接收者与抛出异常对象身份全部双 CP/JIT/移源 OneFile 字节及 exit 等价。
  永久正回归位于 `tests/e2e/phase3/m3_15_ordinary_mi_property_setter_entry.py`、
  `tests/cases/ordinary_mi_property_setter/`，源码逐字同专项。
- 旧 property root / single、旧 cached-only、旧 mixed helper+cache 各自真实实物仍
  双 CP 等价，没有新 updater MemberRef；旧混合 class setter ABI 原样。
- 十二真实静拒（E0100，无 PE/ILC/launcher）：module/local/fake 装饰器遮蔽、
  alias-target 更新、继承/global fallback、getter/deleter 更新、slots/metaclass、
  本类 own cache/own helper 与 updater 未证组合。metaclass 的 JIT 原先也拒绝，
  其他这些 CP/JIT 原有语义不借本证明扩 AOT。
- external_shadow：CP/JIT 原生输出实际 `before False\nafter True\nactual external shadow`；
  旧 AOT 静拒。新真实 AOT 仅在实际外部改绑已发生后（`before False\nafter True`），
  到达新 raw-property 冷入口并明确 NI，未执行伪访问器。这是明确非 CP 等价，不称支持
  shadow 或允许任意描述符。

新冷 `PyOps.CaptureLinkedPropertySetter(object,string)->object` 的实际 MemberRef 与真实
ILC Runtime MethodDef 签名 `00021c1c0e`；实际 @live Root 单次捕获→实际新函数调用→同键
写入偏移：Entry 589/693/710、hard 581/686/704、repeat 589/694/712 与 754/859/877。
实际 raw alias 2/2/3 次。八个真实编译器生成 MIR 的篡改反例逐一拒绝，managed 实物验证
规范 accessor 保留 getter/前两代对象及无 pending 接收者拒绝。没有新 owner 或 layout 标记。

真实原始门：51603555488（独立 4826 基线，16 组，其中两个旧物理正及三个待修静拒）、
51605460772/job159504342007（实际八变异、严格 lint、managed 1/1）、
51606426429（上述产品实物及所有明确边界）。不是完整 property 协议、NetworkX 兼容或性能结论。

# 原生 Hashable 类关系（有限核心）

`collections.abc.Hashable` 是实际非泛型抽象根，保留真实 `__hash__` 默认体、冻结抽象集合与
canonical 对象身份。不把本根加入现有泛型 ABC/类发布/实例星号导入能力集合。

`issubclass` 对已完成的本地普通类使用实际继承链的 raw `__hash__` 槽，缺少 own/inherited
槽时由普通 object 根提供默认 hash；None 槽不满足协议。非 None 描述符或不可调用值仍满足
结构关系，不执行它。已验证 list/dict/str 派生布局保持原来的冻结根槽限制。实例键遮蔽不影响类槽。
正、负结构检查用真实类的弱缓存，正结果保持，负结果仅随现有真实 Mapping 注册 token 失效。
查询类对象作为值不预热该类实例的结构缓存。

已验证驻留内建类型关系与当前3.12语言合同：tuple 即使含不可哈希元素仍是 Hashable；
dict_keys/items 与 dict_values 的关系分别由实际类型决定，不改现有 hash() / 哈希容器行为。
slice 的槽按当前3.12合同（3.9无此槽）；其它未验证 native 类型（含 mappingproxy、
deque、memoryview 等）及 foreign、用户类代理/未知元类明确拒绝。普通 dict view 直接 hash()
的旧差异、超范围类型、特殊派生布局、ABCMeta 反射、虚拟 Hashable.register、直接修改根协议、
私有缓存清除、typing.Hashable 与完整 numbers ABC/分数实现不属于本切。

Hashable 的真实根导出与原18个冷ABC authority 分别冻结；不据模块名称取得普通 class base 准入。
未实现本根的 live mappingproxy 类字典，`Hashable.__dict__` 明确拒绝读取；不改变普通类原有快照。

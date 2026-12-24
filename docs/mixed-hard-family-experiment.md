# 独立硬家族与普通嵌套实例（显式实验）

默认行为不变：先前原硬站点遇独立嵌套来源且未组合时明确 E0100，不静默退回静态错误值。仅 Linux 可信单根普通硬源图的 WIP 实验：

```sh
cargo build --release -p ryupy-cli --features native-mixed-hard-families
ryupy --native --experimental-mixed-hard-families run entry.py
ryupy --native --experimental-mixed-hard-families build entry.py --onefile
```

编译feature与每次显式请求均须开启。不改变 Runtime 对真实 Register/Seal/getter/父子路径的原协议，不用 CPython 执行应用。仅同一闭图原先实际认证的 Legacy hard package family，和原已独立选定的普通顶层嵌套 Instance 模块，两者严格不交。原 Instance AST、Env、owner、全部部署锚检查仍照常进行；AOT 仅把真正 Legacy family 写入独立 V3 权威载荷。新 artifact schema4 内的 default_source_plan 子合同 schema2 明确列 hard_authority_modules 与 automatic_instance_modules，真实冷权限载荷 SHA256 独立于普通文件历史空摘要。JIT 只使用真实 Kind1 源登记。

不支持其他自动 owner、显式资源/绑定/provider、未知/候选/多根/链接歧义、实际 Instance 调用者借 Legacy 硬导入、未证明相对/包目标、同家族的类/函数来源或 C3 包中转组合。新证据不赋予 instance.__get__、类域/forward/外来布局的新权限。缺少真实 proof 时明确拒绝。无实际认证硬站点的旧安全普通导入不因此取得额外权限。

本分支只为独立验证，未宣称默认晋升、跨平台或整包兼容。须通过原 mixed/named 实际副作用、旧边界、真实 PE/ILC 与删源搬迁、双 CP 以及完整规格后才接受本显式范围。

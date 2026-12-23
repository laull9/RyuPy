# 独立预编译 exec 正文：仅编译暂存，未接入执行

`ryupy-driver` 的非默认 feature `experimental-exec-units` 提供
`exec_units::stage_literal_exec`。普通 CLI 不选择此特性；此提交不改变运行时或固定项目得分。

- 把 UTF-8 源作为独立的 `<string>` 登记到 SourceDb，传入目标 Python 语法版本；不同来源即便显示名相同也有不同 FileId。
  目前仅处理零继承标志、最大 1 MiB 的字面量 exec 输入。它不是 compile() 接口；尚不支持 eval/single 模式、替代文件名、优化级别、代码对象或动态文本。
- 先用原有目标版本解析器，解析诊断保存于来源上，不发射任何恢复前缀。Ruff 信息不是 CPython SyntaxError 精确的 msg/offset/text；
  将来只有调用发生且异常来源/坐标合同通过，才允许投递。
- 解析成功后走普通实例作用域 HIR、类型检查、MIR 构建、MIR 与代码来源双校验。编译器能力不足与解析错误是两种不同结果。
  结果只供只读检查：没有可导入模块、没有在任何解释器执行正文，也没有“转绿”的 CLI 使用路径。
- 常驻测试同时验证顶部真实状态读写、嵌套函数 globals 读取、参数不误走 globals，以及 3.9/3.12 对同一语法的区别。

下一阶段应为顶层绑定实际的 locals/globals/builtins、为新函数只保留其真实定义 globals；不靠普通模块初始化器注入元数据，也不从静态槽拼镜像。
再连接编译器生成的独立函数与调用目标身份，验收替代 callable、延迟错误、真实 JIT 和去源码搬迁 OneFile。
运行期任意新文本继续拒绝，原样生成的第三方代码只能作为通用能力的对照。

```sh
cargo test --locked -p ryupy-driver --features experimental-exec-units --lib
```

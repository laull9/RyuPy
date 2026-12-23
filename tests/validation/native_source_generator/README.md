# 有限闭图真实源码生成（独立 opt-in 提案及预注册用例，尚未通过）

父产品 70f85f82983361fe2e254ae47ab7ae09de313f58 已有独立真实 code unit/owner/alias
的静态有限来源能力；本切不改默认、不假定任意动态文本支持。两份非第三方领域输入由普通函数
真实执行构造源码，finite tuple 循环、fresh list append、exact str join、字符串/整数简单格式。
不能凭编译器预计算的等值源码或公开字符串对象授权，必须绑定真实生成调用点、实际定义和 owner
代际、参数来源与本次调用，在正常生成执行后检查真实结果。生成前缀观察/失败、替换 compile
目标、globals/locals/代码常量所有权与真实异常均不可省略。先固定双 CP + 精确旧 CLI 红，
后续按通用证明范围实施，不因应用名字或第三方项目特判。

native-only 负控 unproven_equal.py 从实际stdin读取恰等于billing成功源码的文本，保真实
生成调用、副作用和替代compile callable，但canonical未知来源/公共dict槽均拒绝；CP
正源由同次原始billing生成证明，不以fixture中的字符串相等作为授权。

实现候选使用独立 Cargo feature `native-source-generator-proof`（包含已有 native-compile-units），
运行时相关入口独立条件编译。HIR只传固定exec filename/mode及直接source调用候选；
MIR实际FuncId、普通Legacy静态函数的公开实例槽和私有origin同时存在才签发。
真实compile先冻结，实际generator仍调用一次，未知证明退回原普通调用；canonical
仅在真实生成者与私有origin身份、完整实际源码与静态recipe均相符后选已链接委托。
分析域仅有界ASCII字符串/i64整数/不可变tuple、私有列表、有限foreach、append/join/简单格式；
生成前缀效果只分析与源码数据流隔离的不可变入参形状，实际副作用和失败完整执行；
私有容器逃逸、未知循环/属性/格式、closure/provider/trace/非Legacy域明确拒绝。


首切只真实Legacy入口同模块普通直接FuncId，不给被导入模块及公共动态槽签发证据。
rebound_entry.py 对入口动态生成别名更换并原值恢复，始终沿实际生成和compile替换；
cross_module.py + foreign_builder.py 对普通导入模块生成来源明确拒绝，保替代调用及实时副作用。
后续若普通模块需写代际许可另切，不由相同Python对象引用恢复权限。

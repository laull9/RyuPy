# 完整链接 MIR 本地诊断（独立候选）

普通 dump 仍只查看入口所在的单源阶段。需要观察实际多源构建时，可以显式请求：

    mkdir -m 700 /tmp/ryupy-my-private-report
    ryupy --native build entry.py --diagnostic-linked-mir /tmp/ryupy-my-private-report/graph.jsonl

加 --aot 选择原真实目录 NativeAOT。首切仅支持 Linux glibc x64 的普通原生 build，不支持
run、dump、OneFile、应用包、provider、显式资源或固定外部绑定及实验执行域。报告路径
必须绝对、父目录预先存在且私有、与源码/搜索/产物树分离，不允许覆盖或符号链接；
其它平台明确拒绝诊断选项，旧编译路径不受影响。

## 观察点与格式

在本次通过链接、导出、实际绑定后的最终 LinkedProgram 和真实管理程序集成功发射后，
以同次代码发射报告和真实 PE 字节生成本地 JSONL schema 1，不重新编译或运行应用。
每行有 record 键；header / module / global / class / function / local / block /
statement / terminator / region 等记录保留实际链接编号、源函数区间、类型、控制流、
引用角色和有序指令。每个函数对应该次发射的真实方法描述摘要及类型内方法序号，
不是CLR metadata token。footer 只在完整输出后出现。可用实际 PE 校验这些描述摘要。

源摘要来自本次真实编译文本，非普通交付清单中的历史空摘要，不改变发布清单。
报告不输出原始文本、字节/字符串字面量、绝对或虚拟源码路径、环境、provider配置、
元数据载荷或授权凭据；名字、字符串、Unicode及大整数字面量为报告内不透明等值编号
（不允许由编号推导原值或授权）。小整数十进制精确值、浮点位模式可用于算术分析。
报告仅表示完整的编译结构，不能重建原Python源码、反向导入编译器或证明运行时可达性。
它仍可能含应用敏感结构/数字，应仅在所选本地私有目录保留。

输出有严格字节、记录、集合、操作数及深度上限；超限、路径变化或诊断写入失败
不发布不完整报告，不覆盖现存文件。普通构建仍按原事务执行。诊断临时文件只在
私有已验证父目录中独立创建、写入后同步，普通发布成功后 NOREPLACE（不覆盖）
原子提交；若不可用则另报诊断状态。诊断不进入dist、OneFile或manifest，无自动上传。
该报告不是性能数据，也不改变优化器、运行时或权限边界。

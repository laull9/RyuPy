# 真实 run 应用参数

旧 `ryupy run entry.py` 不改变；新 `ryupy --native run entry.py -- --count 2 湘江`
只把第一个明确分隔符后的真实参数以原 OsString 交给已编译托管入口。
空字符串、空格、引号、反斜线、Unicode、短横/双横及与ryupy选项同名的文本不再次解析。
非Unicode OS参数在启动编译/应用前明确拒绝，不用 .NET 的有损转换代替。
不改 build、dump、应用发布模式、现有退出码处理与直接 OneFile 参数契约。
Linux原生Loader和Windows/macOS平台结果由各自的真实验收记录，不推断未运行平台。

`entry.py` 本身不注入任何数据：读取当前 sys.argv[1:] 与真实退出码。
`probe.py` 固定双CP、直接JIT DLL、实际CLI wrapper、实际ILC PE与删除源码/构建目录后搬迁唯一二进制，
比较原始stdout/stderr/exit；Linux额外保真实两loader证据。

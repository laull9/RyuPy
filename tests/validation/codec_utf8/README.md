# 私有 UTF-8 strict 状态核心

以 CPython 3.9.25 和 3.12.13 分别运行
`python -EBS tests/validation/codec_utf8/verify.py`。要求 .NET 10 SDK。
测试在仓库外构建隔离的友元程序集，临时文件随进程退出清理。
没有修改运行时、模块注册、错误体系或 Click，也没有导出 CodecInfo。

- D：真实 CP 非终结/终结解码 vs CLR 字节核心。空串、全部一至二字节组合，
  以及三至四字节边界。比较实际结果、消费量、错误对象内容、范围、原因与消息。
- E：逐块覆盖所有 Unicode 标量，验证编码、消费码点数和回读；另含代理项负例。
- I：增量解码前缀、失败后原状态、final、快照、重置、恢复。只检验可达状态；
  不把非法 setstate 参数、可变 errors、输出对象身份列为已支持。
- R/W：真实 CP io.BytesIO 与 RyuPy 的 PyIO.CreateBytesIO 两侧独立执行。
  比对 read(size, chars) 的每步字节余量、字符余量、流位置、seek/reset 与 EOF，
  以及 write 成功和编码失败后的输出。未支持 firstline、readline、代理属性和资源生命周期。

这不是 JIT 或单文件验收。未实现搜索钩子、注册缓存、CodecInfo 真元组与类绑定、
严格模式以外的错误策略、完整异常属性、其他编码。不得以此判定原先项目通过。

# v15 已验产品的真实 traceback 格式诊断

独立旧实物，不改任何 Runtime/driver。对照实际 error.__traceback__ 传播链与 traceback.format_exc/print_exc 中**实际生成文本的帧名单与行号**；CP源行展示、CP版本诊断词及绝对路径不当作本合同。普通匹配 handler、limit 正反、tb_next 截断恢复、真实writer写空串/错误上下文、cause/context/抑制、显式/bare raise、真实class内部callee自捕及活 finally 传播分开。CP3.9.25/3.12.13即时原输出、default/native双PIC/实际PE和删源搬迁OneFile。保实际版本/错误与PE来源，无class-frame新实现、无sys API、无性能或包声明。

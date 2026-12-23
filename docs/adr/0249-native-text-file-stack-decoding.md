# 独立候选：严格文本磁盘读取复用栈字符解码

保持原逐字节 UTF-8 宽度规则、真实文件游标/tell cookie、CR lookahead 恢复、五种 newline 模式、每Python scalar计数和严格 decoder 异常映射。仅 PyIO 工厂事实已验证的 UTF-8 / ASCII / Latin-1 + ExceptionFallback 允许 Encoding.GetChars 把每次完整标量写入 ReadCore 复用的两个 UTF-16 栈单元再 append，不分配原每码点 GetString 的中间字符串。不增加预读、不改写/seek/flush/truncate/错误语义；公开非已认证 codec 构造器仍走原 GetString，不限制任意fallback长度。有效成效只能用真实未改原业务 A/B 累计managed分配、双CP/JIT/搬迁NativeAOT及旧I/O正负合同；不将采样栈份额或allocation等同CPU/RSS/速度。

发现边界：E828长Markdown在真实set <=语义首错，不计profile；d5b原Git树索引/Tabulate真实文件表/Toml原Cargo.lock三个实际业务共同5%采样门未达（后两保持失败）。另独立预注册真实VSCode 1.95.3 package-lock.json 701983B 与同一Git树索引均有稳定System.String@RawCharacter采样帧，作为新候选依据，不修改旧结果。固定A/B主门两真实业务每个原生AOT累计managed bytes降幅≥5%且≥128KiB，低占比Tabulate/Toml保持实际正确，完整回归；非速度评分。

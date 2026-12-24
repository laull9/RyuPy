# 现有显式选项真实审计
原v15全验，沿相同4原固定入口，用现有 --onefile --onefile-symbols detached，仅 Linux glibc x64（不是新产品或默认改动）。逐原完整同SDK .dist 与实际压缩payload对齐，只允许精确SDK .dbg一条sidecar从manifest/归档移入保留的完整symbols kit，原入口bytes/所有资源/许可证及其余数据保持，original/embedded/pair SHA/CRC/Build ID复证，真实只搬壳双CP和loader。记录另次默认实际shell字节和此次opt-in shell字节差（独立编译，不能作为每文件joint Brotli归因），另报完整保留kit和整体逻辑字节。不测速/删除调试/改变默认或平台边界。

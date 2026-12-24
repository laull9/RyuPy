# 显式 wheel byte-data 资源（Linux glibc x64、macOS arm64）
 
只支持用户明确选择的原档和精确文件；不自动扫描安装环境、执行包或setup，也不把 RECORD 当作授权。普通 `--resources` schema1、默认发布、OneFile 与 provider 原约定不变。此入口不授予额外 import 或原生加载权限。

```sh
ryupy app.py --native --mode standalone -I site --include-module pkg --wheel-resources request.json -o dist
```

`request.json`（archive 为相对请求文件的 portable 路径；search_root_index 为 -I 的从零计数索引）：

```json
{"schema_version":2,"wheel":{"search_root_index":0,"archive":"wheels/pkg-1-py3-none-any.whl","archive_sha256":"实际sha256","dist_info":"pkg-1.dist-info"},"anchors":[{"module":"pkg","byte_data_files":["data/items.dat"]}]}
```

macOS 明确要求真实目录项逐组件实际拼写一致、实际根目录身份唯一且不可变化；不将大小写或符号链接别名 canonicalize 成授权。Windows仍不支持此入口。一个无 build tag、受支持纯 Python wheel；完整原 ZIP 与安装 RECORD、独占普通文件、实际源码解析、原档/安装/编译源码字节同一及同根唯一file归属。精确选择必须在真实普通硬包下，不能通配/覆盖或重复/跨根。拒代码、原生、已知执行/归档格式、执行/特殊权限、链接、歧义、未知格式的安装库存和超预算。用户明确选择的 opaque byte-data 不被解释为代码或自动加入其它文件。原档单文件16 MiB、解压/安装总量64 MiB、行/条目4096、精确资源1024、anchor256、目录深度64。许可及元数据保留在独立 `internal/wheel-inventory/v1/<dist-info>/files`，receipt 含真实摘要、实际 source id 和 owner；数据继续使用既有 `internal/resources/v1`。主artifact schema2，只有新授权字节资源和sidecar写真实摘要；不声称动态依赖闭包完整。一次 owned attempt 检查冻结快照、发布、候选及安装后同一实物证明，失败沿原事务回滚。

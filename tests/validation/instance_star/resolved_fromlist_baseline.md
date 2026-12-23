# 真实已解析包的具名 fromlist：改前基线

两个独立冻结入口在 CPython 3.9.25/3.12.13 字节相同、退出零、stderr 为空。`native_resolved_fromlist_graph` 首行 `True False True`，接下来 `(True, 6) True True True`、`True True False`；验证活跃自己和祖先、子包完成后二次具名读取、None/既存普通值遮蔽同名文件、重复别名与真实缓存身份。`native_resolved_fromlist_retry` 的四行为 `False True False`、`True ['finish', 'missing']`、`True True True [11]`、`False True`；第二个直接子初始化失败，已成功的第一个子项保留在缓存，失败父代清除；重试沿用旧子项但不把它挂回新父。

原始 f9b511f9 --native --experimental-origin-registry-tree oriole|tundra run 及 build --onefile 均在第2个实际 from 语句拒绝，分别是对本包的 [shadow,mint] 与 [ice,bridge]。尚未产生二进制或正确性得分。这些 fixture 没有真实项目名称或适配逻辑。

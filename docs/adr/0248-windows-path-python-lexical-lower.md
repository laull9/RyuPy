# Windows 词法 Path 比较键使用 Python 默认 lower

既有 WindowsPath 使用 CLR OrdinalIgnoreCase，实际双 CP/原生 CLI 对 dotted I（\u0130 与 i+\u0307）、σ 与 ς 的相等、hash、set、dict 结果相反。Windows 的词法比较用固定 UCD15.0.0 默认 lower，按官方 UnicodeData / SpecialCasing / DerivedCoreProperties 生成数据，含 U+0130 唯一默认一对多映射与 Final_Sigma 上下文。比较与 hash 复用不可变对象的同一惰性 key；不改变显示、__fspath__、全局 str.lower、路径构造和真实文件操作，POSIX 仍按原始字符串比较。不是 casefold，不进行Unicode规范化，不向宿主询问文件系统名称等价。

RyuPy 既有 UCD15 与 CPython3.12.13 的 UCD15 对齐。CPython3.9.25 的 UCD13 对新增大小写及属性有版本差异，生成器全码点单字符与四种 Final_Sigma 上下文对照分别40/118/414/118/414 项差异；不把版本差异伪报为双版本共同合同。未登记的路径顺序、纯路径类和旧命名空间限制不是此修复的新增能力。

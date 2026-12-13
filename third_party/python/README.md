# 固定 CPython 数据来源

`tests/generate_regex_unicode.py` 通过 CPython 3.12.13 / Unicode 15.0.0 的公开字符分类
及 `_sre.unicode_tolower`、`re._casefix` 生成正则字符/大小写事实表。
原始项目：https://github.com/python/cpython/tree/v3.12.13 。
本目录保留该固定解释器随附 `LICENSE.txt` 的完整原文，不修改或翻译许可文本。
运行时不加载 CPython，不复制 Python 正则执行器；生成器、产物与使用边界见 ADR-0029。

## 地区名纯函数的固定数据

`tests/generate_locale_data.py` 从同一 CPython 3.12.13 的
[Lib/locale.py](https://github.com/python/cpython/blob/v3.12.13/Lib/locale.py) 和
[Lib/encodings/aliases.py](https://github.com/python/cpython/blob/v3.12.13/Lib/encodings/aliases.py)
逐项转写默认地区、地区编码、编解码器别名为 `PyLocaleAliases.cs`；通过该解释器的
`str.lower` 提取 Unicode 15.0.0 小写映射偏移和词尾 Σ 上下文分类为 `PyLocaleLowerData.cs`。
上述 CPython 来源许可见本目录完整原文；Unicode 数据许可见 `../unicode/15.0.0/`。
运行时不读取宿主 ICU、系统地区表或 Python 文件。

在仓库根目录使用固定解释器执行 `python -IS tests/generate_locale_data.py --check` 校验，
去掉 `--check` 可重新生成。执行 `python -IS tests/validation/locale_names.py` 会再将私有
`PyLocaleNames` 的普通 CLR 字符串结果与同次 CPython 的 `locale.normalize` 和
`gettext._expand_lang` 比对，包括顺序。此处只支持默认别名表，不处理被改写的 Python 字典、
非字符串对象和主动拆分相邻高低代理码元的 Python 字符串元数据。不注册这两个模块，
也不决定默认目录、环境变量优先级、文件探测、目录缓存或翻译回退。

### 原生字符串标识符判定

`PyIdentifierData.cs` 由 CPython 3.12.13（Unicode 15.0.0）的公开
`str.isidentifier` 对所有码点逐一判断起首和续接生成。
`python -IS tests/generate_identifier_data.py --check` 可用该版本复核；
去掉 `--check` 可再生成。数据许可另见 `third_party/unicode/15.0.0`。

这是原生运行时固定的表，不随打包的 Python 版本切换，也不依赖系统 ICU。
相较 CPython 3.9.25（Unicode 13.0.0），新增 4863 个起首兼续接码点、
185 个仅续接码点，无移除；不能据此宣称与 3.9 的全量 Unicode 一致。

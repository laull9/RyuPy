# 原生 gettext：静态归属的 GNU 目录

此切只处理静态导入 `gettext` 的纯原生产物。源码图有同名模块、选择外部
provider 或原生固定绑定时不接管；动态导入不保证保留。原生默认域是
`messages`。不改 `sys.base_prefix`，也不从宿主 Python、当前工作目录、
可写 `__file__` 或产物旁自动发现翻译。每个产品只有编译期封闭的目录集合；
未声明时编译器明确签发空集合，而非把翻译函数改写成恒等函数。

## 声明与构建

使用 `ryupy --native build app.py --native-locales locales.json --out-dir out`。
例如用标准库生成目录清单：

```python
import json
from pathlib import Path

mo = Path("share/locale/fr/LC_MESSAGES/messages.mo").read_bytes()
payload = {"schema_version": 1, "owner": "__main__", "catalogs": [
    {"language": "fr", "domain": "messages", "mo_hex": mo.hex()},
]}
Path("locales.json").write_text(json.dumps(payload), encoding="utf-8")
```

`owner` 必须为同一源码图最终发射的模块名。清单只接受固定字段，不执行消息目录中的代码；
目录只来自显式声明的 GNU 二进制数据，不能指定运行时读取路径。语言、域各最多
128 个 ASCII 字符（字母数字及 `_ . @ -`，不接受单、双点名）。按键精确区分大小写，
使用固定 CPython 3.12.13 的地区名扩展顺序，目录名按 `share/locale` 下的实际子目录填写。
清单与序列化后单份静态载荷上限 2 MiB、64 目录；与其余静态载荷共用 #US 堆预算。
CIL 传递生成程序的真实类型 token 及常量，跨产品覆盖或延迟覆盖失败。
`--native-locales` 与 AOT 的 `--resources`、provider 的 `--bundle-data` 互不替代。

## 覆盖与边界

- 只有 `gettext`、`dgettext`、`ngettext`、`dngettext`、`pgettext`、`dpgettext`、
  `npgettext`、`dnpgettext` 的字符串消息、整数计数。默认域不提供修改操作。
  动态安装、`find`、`translation`、可变 `bindtextdomain`、自定义类等不注册。
- 每次查找按 `os.environ` 中 LANGUAGE、LC_ALL、LC_MESSAGES、LANG 首个非空值选择，
  冒号分隔；展开并去重，遇 C 停止。目录按完整产品 ID 缓存，调用不共享可变后备链。
  缺翻译走后备链，最后返回原文或按 `n == 1` 选择原单复数。空译文不当作缺失。
- 非 GNU magic 的显式输入在构建时拒绝；GNU 大版本或数据边界错误按原版域查找的
  OSError 回退。复数语法、消息解码及求值错误不回退。只支持 UTF-8、ASCII、Latin-1 子集，
  不支持的编码、非整数、成本超限与尚无 `struct.error` 身份的短表显式拒绝。
  未对齐异常附加字段、任意非字符串调用、跨解释器重入或 Python 级可变全局重绑定。
- 数据由 `tests/generate_locale_data.py` 重建，来源及许可见 `third_party/python`。
  GNU 复数表达式由封闭语法树解释；不执行字符串或启动 Python。

在 Linux 用固定解释器执行
`python -IS tests/validation/gettext_native.py /path/to/ryupy` 做真实 JIT 搬迁差分。
原版 Click、NativeAOT、各平台发布是独立验收，不从此测试推断。

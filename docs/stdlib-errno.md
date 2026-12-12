# 原生 errno 的目标 ABI 范围

仅默认原生路径中的整数常量与可写 `errorcode` 字典。按运行产品 RID 选列，首次取属性才构造字典；
构建和运行均不查询 Python，也不加载本机 C 头文件。没有匹配目标则不注册。显式 CPython provider
仍按原有模块所有权选择；本切不实现 `OSError` 的多参数构造、`os.strerror` 或导入器优先级调整。
同目录 `errno.py` 在现有源码优先解析器中仍能覆盖原生模块，和 CPython 内建模块优先不同。

## ABI 数据及顺序

- 符号筛选、登记顺序与 Win32 同名冲突规则按
  [CPython Modules/errnomodule.c](https://github.com/python/cpython/blob/v3.12.13/Modules/errnomodule.c)
  并比对 3.9–3.14。按首次插入确定逆表次序，后出现的别名覆盖值。语言版本取原生
  `PySystemVersion`，不从外部解释器推断。对下面三列，3.11 起可见 Darwin 的 EQFULL，
  3.14 起可见 Linux 的 EHWPOISON。没有承诺其它系统或任意 SDK 的全集。
- Linux x64：glibc `errno.h`；例：EAGAIN 与 EWOULDBLOCK 同为 11。
- macOS arm64：Darwin UNIX03 用户态，Zig 0.14.1 的 macOS SDK 头文件表与
  [Apple XNU](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/errno.h)
  对照。目标 SDK 截至 EQFULL，不纳入内核 ERESTART 或更新 SDK 的 ENOTCAPABLE。
- Windows x64：[UCRT errno.h](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/ucrt/errno.h)
  与 [WinError.h](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/shared/winerror.h)。
  不能直接复制 POSIX 宏：25 个名称优先使用 Winsock，例如 EWOULDBLOCK 为 10035，EAGAIN 为 11。

## 验收

每个发布平台用该机的固定 CPython 及同平台构建产物运行：

```sh
python -IS tests/validation/errno_abi.py /absolute/path/to/ryupy
python -IS tests/validation/errno_abi.py /absolute/path/to/ryupy --aot
```

验收脚本取宿主整数名与实现各列名称的并集，再逐名与 CPython 实时对照；独立比较完整逆表及顺序、
别名、未知属性、缺失键、缺失导入与共享写入。常规 e2e 也会跑 `phase3/m3_7_errno`。
交叉读取 SDK 的检查不能代替各机实跑；SDK 变化导致增删名必须先核对目标，再更新表或分列。

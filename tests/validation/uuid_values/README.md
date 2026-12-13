# UUID 值协议：双开关实验，不作整包评分

本实验只在编译 CLI 时带 `--features native-uuid-values` 且**运行产品**时设
`RYUPY_TEST_UUID_VALUES=1` 才在原生模块表注册 `uuid`。普通编译不包含实现
或环境开关。用 `--native`，无 CPython provider；不改变自动/兼容模式的资格。
并非用此模块替代所有 CPython 版本的标准库。

| 表面 | 已实现的窄合同 |
| --- | --- |
| 构造 | `UUID(hex/bytes/bytes_le/fields/int, version=...)`，恰好一种输入；常用 32 位十六进制、连字符、花括号、URN，16 字节 bytes，6 项整数 tuple/list，非负 128 位整数；CPython 3.12.13 的 version=1..5 只改位，不是对应的生成算法 |
| 生成 | `uuid4()` 读取系统加密随机源 16 字节，置版本和变体位，不使用时间戳、MAC、伪造回退；测试检查位、往返和 128 个唯一值，不据此声称熵证明 |
| 值 | int、hex、urn、bytes、混合端序 bytes_le、fields 和分量、time、clock_seq、version、variant、str/repr、顺序、相等/哈希、只读属性、四个命名空间值、四个变体常量 |
| 明确不支持 | SafeUUID、uuid1/3/5、getnode 等模块属性不存在；传入或访问 is_safe 明确抛 NotImplementedError。不承诺 subclass、pickle、任意 duck 类型/非法类型错误文本、所有 Unicode 字面量和反射等价 |

完整 3.12.13 原版 uuid.py 冻结还受 enum._simple_enum、IntFlag 等协议限制，
本实验没有改写它或添加空模块。NetworkX 3.3 的 utils/misc.py 只导入该模块，
通过这一步不代表项目支持。对 FastAPI fixture 只按哈希固定、逐行提取
HyphenatedUUID 两个方法（去缩进，不改函数体），不加载 SQLAlchemy、不测试 HTTP。

在 Linux x64 依次以未开启和开启 Cargo feature 的 CLI 运行
`python3.12 -IBS tests/validation/uuid_values/gate.py target/release/ryupy [--control]`。
对照只测普通 JIT 含环境开关仍缺模块。实验产物在同一文件上检查未启用时拒绝、
缺失 API 负例及 CPython 3.12.13 字节差分。每次删除源码和 build 后从新目录启动，
空 PATH、无效 Python 路径。只读 CI 必须使用编译器内嵌运行库；本机可用
`--developer-runtime PATH --mode jit` 等显式开发覆盖，报告会区分，不能替代 CI。

增补负例包括错误类型的混合端序输入、构造重复值、字段范围、关键字等。
已知通用参数绑定器在零位置形参收到一个位置参数时抛 TypeError 的英文
单复数与 CPython 有别（如 `uuid4(0)`）。本实验不改通用绑定，也不为该模块
改写错误文本。值协议不覆盖该消息差异。

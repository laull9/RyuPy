# int.from_bytes：原生接口候选

这是独立的内建方法差分，不依赖特定项目或 Random 补丁，不改变项目通过数。运行以下命令时使用 Linux、真实 CPython 3.9.25 和 3.12.13，证据路径必须是新目录：

```sh
unset RYUPY_RUNTIME_DIR
"$CP312" -IBS tests/aot/int_from_bytes/check.py --cp39 "$CP39" \
    --oracle-only --evidence "$TEMP_ROOT/bytes-oracle"
"$CP312" -IBS tests/aot/int_from_bytes/check.py --cp39 "$CP39" \
    --cli "$CLI" --runtime "$RUNTIME_DIR" --evidence "$TEMP_ROOT/bytes-jit"
"$CP312" -IBS tests/aot/int_from_bytes/check.py --cp39 "$CP39" \
    --cli "$BASE_CLI" --runtime "$BASE_RUNTIME_DIR" --roots-only --evidence "$TEMP_ROOT/bytes-roots"
```

第一条只验证 CPython 差分，不说明 JIT 或 NativeAOT 成功。第二条要求 CLI 已启用
`native-int-subclass`、配套的 Runtime 以 `-p:NativeIntSubclass=true` 生成；
第三条在普通 Runtime 跑三个新非派生入口，派生样本只跑 CPython，并单列未测。
两档另复跑未改动的 tests/e2e/phase3/m3_7_integer_roots.py。
脚本核对 JIT 产物中的实际 DLL SHA。根方法没有新增开关。所选样本都要求非空输出、无 stderr、退出码 0；
异常用例由原脚本捕获，核对类型、文案及可见副作用。没有重写源入口，也不将字节逻辑委派给 CPython。

- `common.py`：显式字节序、关键字、空输入、正负及大整数、bytes、bytearray、切片及
  cast("c") 的 memoryview、列表和元组、整数/布尔类及实例取方法、无关同名方法和非法调用。
- `effects.py`：byteorder 类型先于 signed 真值，拼写检查及缓冲区读取在其后；
  `__bytes__` 优先于迭代。先取得迭代器，再询问源的长度提示，逐个调用 `__index__`；
  首个坏元素后生成器仍能继续。取得迭代器时的 TypeError 转为输入无法转换，
  长度 TypeError 不阻止消费；__index__ 和 __next__ 的 TypeError 保留原文。输入 str、int 或 None 不等价于 bytes(n)。
- `subclass.py`：仅使用既有许可的直接被动 int 派生布局，真实接收类负责结果构造；
  覆写和实例字段优先。没有扩大任意基类、元类、`__new__` 或可写类属性的权限。
- `version.py`：3.9.25 要求 byteorder，3.12.13 省略时采用 big，三位置参数和缺参
  同时含未知关键字的错误文案也不同。其他脚本须两版逐字相同。候选的缺省行为按当前
  3.12.13 基线，**不代表已实现 3.9 目标模式**；没有单 API 版本开关或宿主解释器探测。

边界：只承接 Runtime 既有连续 B/c 视图，released view 必须抛 ValueError。
直接外来输入、signed 或外来整数元素，以及signed 真值的自定义描述符均显式拒绝（NotImplementedError）；
特殊方法沿用本地槽绑定的拒绝边界，不承诺任意 buffer protocol、间接外部回调、
完整反射/签名、极端分配失败或 int.to_bytes。本门不是完整上游项目验收。

## 官方门与日常开发必须分开

默认 `--runtime` **只用于校验** CLI 内嵌的实际 DLL，不传给子进程；指定
`--developer-overlay` 才会将其用于本地 JIT 诊断，该模式不得搭配 `--onefile`。
官方 WIP workflow `native-int-from-bytes.yml` 独立从同树构建两个 CLI，并追加
`--onefile`：默认跑 common/effects，派生跑 subclass；每个用例验证真实中间产物的 Runtime
指纹、使用独立搬迁目录、清除源码及原发布目录、在空 PATH 下运行，再单独通过 glibc
加载日志检查。这一观察不等于静态闭包证明。未跑的 AOT 案例不由 JIT 代替。

默认调用路径在 `CallMethod`、`PrepareMethod` 和获取精确 int/bool 或实例属性时新增
`from_bytes` 分派，保存方法按真实接收类验证。只有旧被动整数布局开启后才能处理用户派生。
这使此前不存在的内建属性可见，可能改变 hasattr 或兼容回退路径。原冻结 20 个入口
自身均无直接 `from_bytes` 文本调用；不能据此推断其上游依赖不会调用，亦不推断性能不变。
当前 `PyObjectExceptions.cs` 改动已命中原 `frozen-projects-jit.yml` 与
`frozen-projects-onefile.yml`，`PyIntSubclass.cs` 已命中 `native-int-subclass.yml`。
不修改这些门、原入口、分母或结论。

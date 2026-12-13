# 只写描述符：隔离验证，非整包准入

只接受真实普通对象类型链上由普通函数实现的 `__set__`，不接受同链上的
`__get__`、`__delete__`、`__set_name__` 或复合包装。声明者和派生类沿用已有
的真实字典/固定槽布局和类版本守卫；未声明该协议的数组布局不因这项能力而切换。
读取优先同名实例值（包括 None），不存在才返回描述符本身。赋值调用绑定的
setter，不隐式写同名属性；异常保留回调已做的修改。删除报告
`AttributeError("__delete__")`，不删除同名字段。直接字典写入绕过描述符。
本切不承诺给现存数组布局实例动态增加描述符能力。

## 测试边界

- `fields.py`：非图对象的两种字段、无缓存基类、继承、同站点重绑、显式
  `object.__setattr__`、旧字典和替换字典、失败前副作用。
- `graph_entry.py`：真实图构造与加边、缓存视图失效、两个字段共享描述符、
  子类覆盖、活字典别名和删除失败。CP 基准从 lock.tsv 锁定的完整原包导入。
  实验输入原封保留 graph.py、digraph.py、coreviews.py、exception.py、以及完整
  reportviews.py；但包入口只含从上游 utils/misc.py 逐字节提取的
  `_clear_cache` 函数，classes 包入口和未使用的 convert 为空。这不是正式入口，
  不覆盖配置、转换、派发、其他图类型和最短路径。
- `edge_entry.py`：用真实边视图检查七个固定槽、
  新增 keys 槽的写入、删除与恢复，拒绝无关属性。仅为新增键使用独立并行边字典输入，
  不能算作 MultiDiGraph 全图用例。
- `late_setter.py`：CP 可以给已实例化的普通类后装描述符；当前未注册的老布局必须
  在修改前明确拒绝，不得忽略回调。这是边界测试，不计作通过的兼容用例。

## 运行

需要专用 `CilEntryProbe=true` 测试运行时和启用 `native-abc-views,native-declared-slots` 的 CLI。
在仓库根目录，以固定 CPython 3.12.13 运行：

```sh
export RYUPY_RUNTIME_DIR=/absolute/test/runtime
gate=tests/aot/setter_descriptor/gate.py
"$CP" -IBS "$gate" --archive "$ARCHIVE" --mode cp --evidence "$E/setter-cp"
"$CP" -IBS "$gate" --archive "$ARCHIVE" --mode jit --cli "$CLI" --evidence "$E/setter-jit"
"$CP" -IBS "$gate" --archive "$ARCHIVE" --mode onefile --cli "$CLI" --check-loader --evidence "$E/setter-onefile"
```

每次都从锁定归档重新解出整包，核对 CP 正常输出和带跟踪的输出，再核对隔离输入的
同版本 CP 输出。脚本不裁剪 reportviews.py；缺少独立普通根非空槽授权必须失败。
JIT 另查旧布局的明确拒绝。三种模式独立出证，不接受复用旧证据目录。
NativeAOT 以同次打包得到的目录版和 OneFile 分开运行。移除解包源码和构建树，
清空 PATH，使用含中文、空格的搬迁目标；运行 OneFile 前再移除目录版。
`--check-loader` 在 Linux glibc 独立复跑并保留动态加载观察，不推论静态链接行为。

按模块、限定名、行区间及实际调用次数比对指定方法和输出；入口缺失、来源未知、
调用次数不符均失败。证据包含每份输入和运行时、PE、原生产物的摘要。
这不是整包入口、全闭包零解释执行或性能证明。临时源和测试产物不入库。

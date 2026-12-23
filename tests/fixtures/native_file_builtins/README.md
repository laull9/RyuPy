# 原生文件入口的内建模块（显式候选）

构建 `cargo build --features native-script-builtins -p ryupy-cli`，然后用
`ryupy --native --native-script-builtins run entry.py` 或同选项的 `build entry.py --onefile`。
默认编译不包含内建字典的写守卫，不改变默认模块启动或普通字典热路。

* 仅当前 Linux 文件执行入口的顶层裸读 `__builtins__` 能请求该协议。不可由导入
  同名源码、普通实例、provider、注册表/缓存替换或没有 AOT 元数据锚的入口取得。
  无需求的普通模块仍按旧计划编译；旧 `--instance-module __main__` 不能选入 AOT。
* `identity` 检查预置的 `sys.modules["builtins"]` 是真实模块；之后 `import
  builtins`、公开入口槽与该对象相同。普通导入模块持有同一对象的实际
  `__dict__`（不是复制品），其中的 len 与模块属性为同一对象。
* `shadow` 验证文件帧的公开槽可以重绑或删除，并不替换已经捕获的内建环境。
  `guard` 在 CPython 上会成功修改并恢复；本候选明确拒绝影响静态调用目标的
  共享字典写、外部替换入口槽。这组负例不是 CP 兼容性成绩。普通新建字典不受限；
  离开所选脚本后不改变其它宿主执行的旧语义。
* `captured` 保留实测版本差异：CPython 3.9.25 在同/异模块调用以及恢复之后
  分别为 TT/FF/TT，3.12.13 为 TF/TF/TF。没有冻结版本的实现不能任取其一；
  编译期拒绝该轮重绑加新函数，不退回 CPython。
* `host` 通过同一产品 Runtime DLL 在独立进程验证原始注册/缓存身份、脏初值、
  未定位入口、正常和异常退出。这里没有开启入口 globals()、完整内建表、动态
  builtin 派发、跨线程嵌入协议或不受保护的全局写入。

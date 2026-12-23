# 实验：stock 源模块导入归属

这是一次 **导入边界** 验证，不是沙箱或“没有业务 Python 帧”的证明。宿主只读运行配置
`ryupy-cpython.json` 的版本化对象，不读部署报告、路径、帧标签或性能结果授予权限。旧版 schema 1
沿用原有 provider 选择，禁止夹带此策略。schema 2 必须携带策略，旧桥会因不认识版本而拒绝。

```json
{"schema":2,"cil_import_policy":{"schema":1,"compiled_modules":["__main__","ledger","ledger.rollup"],"builtin_interfaces":["sys"]}}
```

- 第一切限 ASCII 完整名，源模块必须有父包并使用 `RegisterStockModuleSourceLocated`。
  运行时在导入前对比不可变注册令牌，即便同名注册失败后注册表已经被覆盖也不能执行替换体。
  不接受入口委派、动态 inspect、未列名源码或顶级包前缀扩权。此模式下导入缺失子模块
  会产生明确的策略拒绝，不承诺所有动态包的异常文案已与 CPython 一致。
- 只开放显式列出的 `sys` / `builtins`，不按原始 `modules` 清单扩权。宿主的标准流内部访问
  独立使用固定的 `sys` 身份，不等于应用声明了该内建模块。禁用环境变量不能关闭已配置的策略。
- 时序：原版隔离启动完成后、应用执行前固定两个内建的真实对象，再安装原生 finder。
  provider 安装后执行托管导入检查，原生 finder 在查询和创建阶段要求已注册的编译令牌。
  未列名请求抛错，不能让常规查找器接着搜索磁盘；既有默认 profile 不变。
- 编译器实际发出的 `IMPORT_NAME` 在调用原始 `__import__` 之前验证执行令牌、规范 importer、
  相对导入的固定包名和 `__package__`，再验证完整名、父包及 fromlist 中已登记或已缓存的子模块。
  覆盖编译导入的 CP 缓存命中；未登记子名仍可为普通属性。仅计数检查次数，不将导入成功等同于模块正文已执行。
- 盲区包括策略激活前的启动和 helper、绕过编译 IMPORT_NAME 的 Python `sys.modules` 缓存命中、
  自定义导入器或替换 finder、手工执行代码、扩展直接调用和终止尾链。已冻结的是对象身份而非
  对象所有属性。没有通过该门证明原生扩展、任意调用目标、编码器、反射、所有导入或清理回调
  均可信。报告 `runtime_complete=false`；拒绝计数是观测，不能倒推全生命周期闭包已验证。

## 运行

Linux x64，.NET 10，固定 PBS 3.12.13。使用真实产品 DLL 和 shim，入口、包和子模块为 C#
测试委托，按编译器的 stock 登记 ABI 调用；不替代从 Python 源码经 CLI 到 NativeAOT 的验收。
反向导入直接使用真实 PyImport_ImportModule，磁盘负例另起默认兼容宿主确认文件确实可执行。
预存别名对照中，裸 PyImport_ImportModule 得到缓存对象，而编译 IMPORT_NAME 拒绝同一请求；
替换捕获字典中的 __import__ 后，编译 IMPORT_NAME 在调用替代函数之前拒绝。
可选 `--legacy` 指向 734a148f 的 Release 目录，同时验证 v2 在旧宿主加载 shim 或业务前明确失败。

```sh
dotnet build runtime/RyuPy.CPython -c Release
python3 -B tests/cpython/cil_import_policy/run.py --python /path/to/python3.12
```

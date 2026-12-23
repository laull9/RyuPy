# 原生限定来源图（显式 Linux 试点）

用 `cargo build --locked -p ryupy-cli --features native-qualified-origins` 构建，随后在项目目录运行
`ryupy --native --experimental-qualified-origins 包名 run entry.py`。也可用同一参数执行
`build entry.py --onefile`。独立 feature、命令行请求、实际源图和真实 Runtime 登记四者都要满足；
默认构建、原有混合星号试点及 CPython provider 均无此权限。

- 编译器从入口已解析的唯一 `.py` / `__init__.py` 及不可变文本出发，不按导入文字搜索第二棵树。
  可选来源、外根模块、软/硬链接及错误的源码角色被拒绝。限定目标和每一级父包都必须有本次真实实体。
  函数体不由白名单解释或交给 CPython；在普通原生编译器接受其语义时，可包含循环、分支和类方法。
- 冷链接分别复核来源、站点、真实函数所属的源码、初始化器的数据流，以及最终注册代码和位置。
  未知调用或任意运算符不能作为初始化器证明；精确内建列表自增支持动态构造 `__all__`。
- 执行以当前真实模块字典为准；先初始化中间父包、再重读目标缓存。父包可能已经加载该子项。
  跨层活跃父包读取只允许前面已完成的命名绑定，且复核发起模块、代际与值；不能由碰巧同名的键代替。
  标准失败清理保留已完成的依赖，星号失败不撤销已写前缀，重建的根不会凭空多出旧子项。
- 当前不接受任意根外导入、任意急切模块正文、任意包的 `__all__` 子发现、一般循环导入或自定义导出序列。
  单独的来源观察器只报告冷加载结构，不授予运行权限。固定第三方入口没有通过以前，不计整包兼容或性能。

`tests/validation/instance_star/package_pair_gate.py --qualified` 对比两版 CPython 与真实 CLI。
再加 `--onefile` 验证三种删源搬迁；`--qualified-relative-onefile` 则只重新发布一份用裸文件名构建的产物。

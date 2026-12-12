# 模块级非泛型 type：仅 CPython 对照

手写输入；暂不加入通用产品门的默认用例。用固定 CPython 各执行一次：

```sh
"$PY312" -ESB tests/cases/stock_module_namespaces/pep695_alias/entry.py
"$PY313" -ESB tests/cases/stock_module_namespaces/pep695_alias/entry.py
```

使用 3.12.13、3.13.3，禁止关闭断言。仅依赖标准库。两个模块拥有同名别名、
函数和不同的 globals；验证真实 TypeAliasType 身份、名字、模块、无参数元数据、
定义点环境、失败可重试、首次成功后缓存、直接和间接递归引用，以及非泛型下标拒绝。
LifespanFunc 的结构取自固定 FBA 上游 dd391ee5 的 backend/common/lifespan.py:9，
刻意将参数类型改为稍后才绑定的 Application；没有导入 FastAPI，也不代表项目通过。

接入后将 pep695_alias 加入 tests/cpython/stock_module_namespaces.py 的显式
FEATURE_CASES。每个解释器、每种发布形态均即时生成 CPython 对照，分别执行
jit、standalone、onefile（三者不可用 all 代替）。要求编译三个本地模块、
不委派任何业务源码，删除输入并搬迁后验证输出、模块归属与关闭；另验桥的失败释放、
GC、traceback、不同作用域和泛型拒绝，本输入不为这些条件代签。

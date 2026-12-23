# Mapping.register 虚拟子类

仅为真实 `collections.abc.Mapping` 类对象在普通类属性查找失败后提供绑定的
`register(cls, subclass)`。不将该方法写进 Mapping 的类字典，不让实例继承。
以经过终结的原生普通类或受支持的 slots dataclass 替代类及其直接子类为注册对象；
不为伪同名根、未完成类、外部类、其他内建布局或其他元类提供通路。
注册返回原类。子孙按现有 MRO 身份匹配，虚拟边只参与协议检查，不参与
基类授权、布局、C3、抽象方法或方法查找。

表按真实类身份弱持有，既有映射载体的资格不经此表。首次新增才推进内部版本；
重复、已有子孙、名义子类和被拒绝项不推进版本。ContextManager 已有缓存仅在
版本变化后刷新阴性结果。不借此承诺完整 ABCMeta、其他 ABC 的所有历史缓存行为、
`typing.Mapping`、私有注册表重置或 `abc` 模块。没有公开的 unregister。
CPython 私有清表并不会同步清掉各个根的肯定缓存，不能用删掉弱表条目替代。

## 验证

CPython 3.12.13，仓库根目录。每个入口用新进程，避免私有清表影响其他测试。

```sh
set -eu
src=tests/aot/abc_registration
"$CP" -IBS "$src/oracle.py"
dotnet test runtime/RyuPy.Runtime.Tests -c Release --filter 'FullyQualifiedName~PyAbc|FullyQualifiedName~PyTypingContextManagerTests|FullyQualifiedName~PyWeakKeyDictionaryTests'
for entry in register_entry slot_entry; do
  d=$(mktemp -d)
  cp "$src/$entry.py" "$d/"
  "$CP" -IBS "$d/$entry.py" > "$d/cp.out" 2> "$d/cp.err"
  "$CLI" --native run "$d/$entry.py" > "$d/native.out" 2> "$d/native.err"
  cmp "$d/cp.out" "$d/native.out"
  cmp "$d/cp.err" "$d/native.err"
done
```

- `oracle.py` 仅作独立 CP 对照：公开缓存令牌、循环、弱回收及私有清表边界。
- `register_entry.py` 比对真实别名和导出重绑、已存在的子孙与实例、父 ABC、
  重复注册、错误和跨 ABC 的正负缓存。
- `slot_entry.py` 分开验证同名原类与替代类，以及静态声明 slots 根的真实子类。
  表达式生成的类直接作动态基类仍在既有构造门外。
- 单元测试另查内部版本增量、真正弱回收、静态身份和不可伪造的接收者。

这不是任何整包、动态配置构造、NativeAOT 或完整兼容矩阵通过的证明。

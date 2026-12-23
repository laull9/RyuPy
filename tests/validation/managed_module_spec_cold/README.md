# 普通 ModuleSpec 冷并发诊断（仅托管宿主）

独立诊断，不是 CPython 多线程语言兼容性测试，也不是 qualified 包导入产品。使用 .NET 10，在新进程运行 `dotnet run --project Probe.csproj -- /absolute/RyuPy.Runtime.dll 1 100`（串行）或 `8 100`（同步冷启动）。可选第四个参数 `type` 只取得实际类，`warm` 则单线程先造一个实例。读取的是每个独立实例的真实 name、cached。

实测精确父 4ff7284ed3aa8fd38304d0232a3999e31794b4ad（产物 SHA-256 4ac7039cdd8b822d8e00971c06500c1f48cfe134bcdb5b5f09ef73a0ba5006d2）与 f9b511f9b26a43d08902142e20fd2b68741f8a66（d4b6d1750a2f4684bb682a123eae2a64ed063c8b0be6b9e6d7183ad7c8555b62）分别串行 0/100 错，三个独立冷进程各 800/800 错，最内层 InvalidOperationException 报非并发 Dictionary 在并发变更中损坏。旧父栈为 PyClass.TryLookup → PyObject.InitializeDataclassField → PyObject.SetInstanceAttr → PyModuleSpec.Initialize → PyModuleSpec.New。同一旧父查询 Type 后冷并发 512/512 错，独立首实例热身后 0/512 错；热身仅为诊断对照，不是修复。不能据此断定单次旧测试报告的缺 _cached 与此有完全相同的直接原因，也不能把此宿主调用替代 CLI/AOT 的独立验证。

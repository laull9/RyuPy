# 普通原生异常的根初始化器（当前独立候选）

精确旧 911f8f17 上，原始双固定CP均20行；实际旧 JIT 与删源搬迁 OneFile
同9行错误（[旧实物](https://github.com/laull9/RyuPy/actions/runs/51455688050)）。
根因包括真实用户异常链无法取得内建 Exception/BaseException 的 __init__ 槽、直接根槽缺失、
显式 super 异常布局守卫，以及普通异常 args 重复读取不是同一物理tuple。

本切只给实际编译工厂+真实本地单继承 Exception/BaseException 根的布局签发新初始化器；
直接根描述符、普通绑定和真实用户类起点的 super 共用实际 owner 和 receiver。
原用户初始化器按真实类链查找；显式根槽只替换当前位置 args，不再次调用用户初始化器。
旧tuple仍保持原数组，新槽本身不提前格式化（既有异常工厂行为不变）；错误在新args发布前发生，异常链/notes/属性不重造。
外部异常、伪装类、已标记dataclass/exported异常、特殊内建布局、ValueError 已有独立入口和任意native super起点不扩大。
普通异常的任意 `.args` 属性写入/删除仍走原边界；本切只增加真实初始化器替换args与读身份。
保存的绑定方法也会在调用时重新检查真实类布局/接收者，不能借旧wrapper越过后来失效的许可。
普通非异常super、类型化catch、未认证原生布局及默认普通对象调用路径保持旧约束。

完整原始Python差分保留 direct/chain/fatal、显式起点、绑定身份与元数据、
错误顺序、旧args持有、实际捕获对象。原始Click真实shell两负例另作独立复杂项目回归，
不按项目名或类名作特殊适配，不改变固定项目矩阵口径。

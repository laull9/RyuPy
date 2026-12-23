# 真正的相对 fromlist：原调用者的活动 globals

不可用静态词法包名或 sys.modules[caller-name] 代替定义函数的 globals。基线 083ebdf7 默认相对导入仍编译为绝对原名。context 入口中 CPython 3.9.25 与 3.12.13 相同输出：grove 3、marsh 7、ImportError、TypeError、grove 3、marsh 7、AttributeError、marsh 7。旧默认原生八行都为 grove 3。删除 __package__ 且保留原 spec 时三者仍取 grove 3，不能据此宣称活动元数据已支持。

transaction 中目标首次失败，调用者两个别名都应不变，失败缓存清除，第二次初始化成功。显式 warnings.simplefilter('error') 时，实际查询目标前即应报错，计数仍为 2。CP3.9 为 ImportWarning，CP3.12 为 DeprecationWarning；这不是可忽略的全版本共享输出。两个元数据均无值的 name/path 回退在两版都是 ImportWarning。

# 原生异常备注（CPython 3.12）

`BaseException.add_note` 是实际继承根描述符，保存的绑定方法持有真实异常。
原异常的用户属性存储持有真实 notes list，不重新创建或替换异常、cause、context、
traceback。合法字符串子类原样追加；list 子类使用原列表载荷，不调用其 append。
无 notes 时惰性创建，重复添加保留顺序、删除不清空旧引用；合法用户异常普通
类成员继承与实例遮蔽保留真实别名。显式根调用不进入用户覆写的 add_note。
无效 note 先于错误的 notes 存储报错。

本合同按原生 CPython 3.12.13 语义；CPython 3.9.25 没有 add_note，独立版本负对照。
只覆盖普通异常字段与已有原生异常布局，不扩自定义异常属性/描述符钩子、外部异常
权限、__dict__、日志和 traceback 报告的 notes 格式化或现有一般直接方法捕获时序。

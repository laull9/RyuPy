# 真实已存在 next 槽的有限 getter 协议

仅对实际属于普通类的用户 descriptor，从其真实类型解析普通函数 `__get__`，
并给它原游标及真实游标类。返回对象只作为本次推进的 callable，不再绑定。
公共 next、已验证用户游标内部步进、基本 itertools 消费和 list/tuple/extend
所用的下一项调用共用此能力；既有普通函数直接走原绑定路径。
停止和其它异常由原调用端捕获，未变更其缺槽/default 判断或清理策略。
不扩大 `__iter__` / indexed fallback、任意可调用 getter、`__set_name__`、
异步、数据描述符和其余独立私有消费合同。zip_longest 负控仍拒绝。

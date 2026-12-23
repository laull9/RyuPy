# 普通真实订阅 descriptor 合同

仅将公共下标读取原冷 fallback 中的普通完成实例接入已有有限用户 getter 绑定。
实际 descriptor 是 getter 的接收者，资源/容器及其实际类型是实参，下标对象原样
传给 getter 返回 callable。返回已绑定方法时不再注入 container。不缓存 getter、
不访问实例字典中的同名槽，不重新运行失败或返回非 callable 的 getter。
精确 list/tuple/dict/string、外部 ABI、其它专用布局沿旧入口。
不增加普通属性 descriptor 全域、类生命周期、任意 getter callable、iter indexed
fallback 或 zip_longest 私有 indexed 准入。真实 bisect 公共 API 自然消费 GetItem。

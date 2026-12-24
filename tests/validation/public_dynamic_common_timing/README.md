# 一次独立新预注册：显式共同真实 Runtime 的自然调用保护

旧 51476348212 实际 Runtime SHA 不同未计时，永久 no-score。51479223512 真实重现不同版本/PDB/元数据字节。
51481088322 已通过现有 RYUPY_RUNTIME_DIR 支持的共同资产非计时资格。本试验不改变默认产品、Runtime、源码或评分阈值，
不重计旧 run，不作默认/全局速度结论。

固定旧产品 c1e8d85892e79cfb02b8fee825aa9915e8143b66，新产品 399a0f450148f0f881750ad80d57163b6981c10b
（cdb1 Dynamic guard + test-only catch assertion，未晋升）。两真实 release CLI 各自默认编译；
共同9-file只读内容资产地址 c545484bdc5b6d682077a6b7159e90041849c1e479302621b36b6e647ed1d0ad，
实际 Runtime SHA 4bcb3569c598439fe527f29d4d6d41323a35011302f3b158e3acc51af79fdcfa，
同 runtime tree6faad0587524a46b4f775e75ca00b53749eaf0c7，SDK10.0.403。
先复验实际所有资产SHA、默认实际编译 provenance、双CP3.9.25/3.12.13自然calls.py与identity真实默认/覆盖 JIT，
六实际ILC/PE共同SHA/源码删搬迁/2loader，repeat1/2/3实际外部argv逐字。无 profiler/不执行CP业务。
任何前置失败，不进入计时。

同一真实受证 hot CIL 调用，无 newarr/newobj/box；旧实际direct，新真实public identity + 两臂。
真实CLR宿主使用actual生成PE与actual公开PyFunction owner（不模拟业务函数），每臂3独立进程，
每进程100k预热后三组各300k实际返回引用身份，same true，读取本线程 GC.GetAllocatedBytesForCurrentThread，
不强制GC，不改旧ABI，不记计时；new最大分配≤old最小，否则拒资格。

然后 fresh host 80490b7 strict screen，实际固定CPU与连续cgroup/steal/throttle/pin等记录；
C=旧、R=新，原自然calls.py逐字，重复驱动只在原循环和输出外加1/2/3倍实际argv。固定N=1，
3未计分组每臂original/1/2/3 user20ms–15s且相邻增量≥500ms，才12正式平衡 Latin 块。
不复用旧host/样本；原51e3 gate函数逐字保留，original及repeated user/cpu/wall均须过10ms/250ms/
A-A/漂移/线性/顺序等原阈值，最后R/C 95% bootstrap上界≤1.05非退步。
任何失败记录raw并 NO-SCORE，不改变剂量/阈值、不重复寻绿；只有全部门真过才该自然业务独立非退步结论。
未涉及版本发布或主线默认，禁止把该显式共同runtime控制实验宣传为产品整体速度。

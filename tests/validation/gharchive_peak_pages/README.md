# 独立峰值内存来源诊断，不是新RSS/速度分数
exact v24 72aa23da344f6bd08b9663d7e0ab9a41af8a050b/tree 63eae2d82557fdced51babdcb36d82a52eae8639；同已正式合格的280408原事件/120976 repo GHArchive完整排行、CP双版本/真实source-deleted moved Linux x64 AOT及固定1,449,263B oracle SHA687fc9c6…先复证。此前51549470829正式peak RSS 4.01093×仅同工作负载，CPU/wall仍无资格；不重算该分数。
 
fresh同runner低C supervisor原0/16/64/128MiB匿名逐页touch +96MiB大父污染前后完整校准，每actual parent≤8MiB、actual wait4 peak≥max(32MiB,8×fresh floor)。固定六独立进程顺序CRRCCR，CP3.12.13 vs exact NativeAOT，所有actual完整输出以原oracle cmp。普通同UID own child /proc/<pid>/smaps_rollup 每10ms流式采样（只自己的实验进程，不读用户数据、无ptrace/perf/权限提升），真实pid、seq、Rss/Pss/Pss_Anon/File/Shmem/Anonymous/Private/Shared/Swap字段；若读取EACCES/EPERM或其它真实错误即拒，不重试或换接口。wait4同actual sampled run HWM与max observed rollup Rss绝对差≤max(2048KiB,5% HWM)才标近峰观察，否则仅raw lower bound/mismatch。只实际near-peak页组合，不以Anonymous=managed。读only同真实cgroup memory events/limits前后一致，无CPU计时门/比率。
 
AOT三实际进程使用原有RYUPY_STATS旁路，记录整个进程GC.GetTotalAllocatedBytes(true)、exit GC.GetTotalMemory(false)及GC0/1/2计数（非live峰，不forced GC，不声称该统计无扰动）；不读取其未资格时间指标作为速度。所有原raw保存。只有全部六个actual近HWM才汇总观察到的页分类median；该诊断不输出正式RSS ratio/CPU/wall、managed live peak、GC retained因果或任何新优化，后续需真实额外证据。

原51551426875诊断真实ESRCH errno3在own AOT child321个实际sample后终止窗口出现，实际exit0，原read-only51552460910证据保留，本轮仅test harness窄修：ESRCH后不再读任何/proc，最多100ms只waitid(P_PID exact child,WEXITED|WNOHANG|WNOWAIT)确认真实CLD_EXITED status0，之后真实同PID wait4 exit0才标terminal_esrch_exit_proven，原errno3保留；若仍活/任何其它errno/permission拒一律fail。原六臂、10ms采样、near-HWM阈值/全部其它判据完全不改。100ms仅进程终止安全证明，不是速度指标。

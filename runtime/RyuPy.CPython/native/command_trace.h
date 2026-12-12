/* 显式诊断：只记录固定阶段，不经 Python 标准流、回调、对象或异常状态。 */
static void rp_trace_command_stage(const char *stage) {
#if defined(_WIN32)
    /* Windows 环境和路径保留 UTF-16；不能让代码页改变测试用的中文路径。 */
    const wchar_t *path = _wgetenv(L"RYUPY_CPYTHON_SHUTDOWN_TRACE");
    FILE *stream = path && *path ? _wfopen(path, L"ab") : NULL;
#else
    const char *path = getenv("RYUPY_CPYTHON_SHUTDOWN_TRACE");
    FILE *stream = path && *path ? fopen(path, "ab") : NULL;
#endif
    if (stream) {
        fputs(stage, stream);
        fputc('\n', stream);
        fclose(stream);
    }
}

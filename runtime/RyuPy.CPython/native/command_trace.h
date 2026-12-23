/* 显式诊断：只记录固定阶段，不经 Python 标准流、回调、对象或异常状态。 */
#include <errno.h>

static void rp_trace_command_stage(const char *stage) {
    int saved_errno = errno;
    FILE *stream = NULL;
#if defined(_WIN32)
    /* Windows 环境和路径保留 UTF-16，复制临时缓冲且不丢最近的错误。 */
    DWORD last_error = GetLastError();
    wchar_t *path = NULL;
    if (_wdupenv_s(&path, NULL, L"RYUPY_CPYTHON_SHUTDOWN_TRACE") == 0 && path && *path)
        _wfopen_s(&stream, path, L"ab");
    free(path);
#else
    const char *path = getenv("RYUPY_CPYTHON_SHUTDOWN_TRACE");
    if (path && *path) stream = fopen(path, "ab");
#endif
    if (stream) {
        fputs(stage, stream);
        fputc('\n', stream);
        fclose(stream);
    }
    errno = saved_errno;
#if defined(_WIN32)
    SetLastError(last_error);
#endif
}

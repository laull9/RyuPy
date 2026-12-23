/* 独立 Linux/macOS NativeAOT 的委派命令借用 SIGINT；普通嵌入宿主和其它信号不变。 */
#if defined(__linux__) || defined(__APPLE__)
#include <signal.h>

static struct sigaction rp_previous_command_sigint;
static int rp_has_previous_command_sigint;

API int rp_adopt_command_sigint(void) {
    struct sigaction previous;
    if (sigaction(SIGINT, NULL, &previous) != 0) {
        PyErr_SetFromErrno(PyExc_OSError);
        return -1;
    }
    /* exec 可能继承 SIG_IGN；已经由解释器处理的信号也不覆盖。 */
    if (previous.sa_handler == SIG_IGN || rp_has_previous_command_sigint) return 0;
    PyObject *module = PyImport_ImportModule("_signal");
    if (!module) return -1;
    PyObject *current = PyObject_CallMethod(module, "getsignal", "i", SIGINT);
    if (!current) { Py_DECREF(module); return -1; }
    int already_callable = PyCallable_Check(current);
    Py_DECREF(current);
    if (already_callable) { Py_DECREF(module); return 0; }
    PyObject *handler = PyObject_GetAttrString(module, "default_int_handler");
    if (!handler) { Py_DECREF(module); return -1; }
    /* 不手写 handler 或伪造 getsignal 返回值；由 stock CPython 安装、分派中断。 */
    rp_previous_command_sigint = previous;
    rp_has_previous_command_sigint = 1;
    PyObject *old = PyObject_CallMethod(module, "signal", "iO", SIGINT, handler);
    Py_DECREF(handler);
    Py_DECREF(module);
    if (!old) return -1;
    Py_DECREF(old);
    return 0;
}

static int rp_restore_command_sigint(void) {
    if (!rp_has_previous_command_sigint) return 0;
    rp_has_previous_command_sigint = 0;
    if (sigaction(SIGINT, &rp_previous_command_sigint, NULL) == 0) return 0;
    perror("RyuPy: restore SIGINT handler");
    return -1;
}
#else
API int rp_adopt_command_sigint(void) { return 0; }
static int rp_restore_command_sigint(void) { return 0; }
#endif

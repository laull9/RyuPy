/* 对真实 shim 验证旧错误保留，宽整数归约不残留错误。 */
#include <Python.h>
#include <stdint.h>
extern int rp_user_hash_result(PyObject *, int64_t *);
#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

int main(void) {
    Py_Initialize();
    PyObject *sentinel = PyLong_FromLong(-1);
    PyObject *large = PyLong_FromString("18446744073709551616", NULL, 10);
    CHECK(sentinel && large);
    int64_t value = 123;
    PyErr_SetString(PyExc_OverflowError, "pending");
    CHECK(rp_user_hash_result(sentinel, &value) == -1);
    CHECK(value == 123 && PyErr_ExceptionMatches(PyExc_OverflowError));
    PyErr_Clear();
    CHECK(rp_user_hash_result(large, &value) == 1 && !PyErr_Occurred());
    CHECK(value == PyObject_Hash(large) && !PyErr_Occurred());
    CHECK(rp_user_hash_result(sentinel, &value) == 1 && value == -2 && !PyErr_Occurred());
    CHECK(rp_user_hash_result(Py_None, &value) == 0 && !PyErr_Occurred());
    Py_DECREF(large);
    Py_DECREF(sentinel);
    return Py_FinalizeEx() == 0 ? 0 : 1;
}

/* 仅独立探针：固定模板生成真实惰性别名，输入均借用，返回新引用。
 * 只接受原生无参 thunk；不解析业务源码、不写模块 D、不保存 CLR token。 */
#ifndef RYUPY_PROBE_ALIAS_TEMPLATE_H
#define RYUPY_PROBE_ALIAS_TEMPLATE_H
#include <Python.h>

#if defined(Py_GIL_DISABLED) || PY_VERSION_HEX < 0x030c0000 || PY_VERSION_HEX >= 0x030e0000
#error "alias probe needs stock CPython 3.12/3.13 with GIL"
#endif

static PyObject *rp_alias_replace(PyObject *code, PyObject *kwargs) {
    PyObject *replace = PyObject_GetAttrString(code, "replace");
    PyObject *empty = replace ? PyTuple_New(0) : NULL;
    PyObject *result = empty ? PyObject_Call(replace, empty, kwargs) : NULL;
    Py_XDECREF(empty);
    Py_XDECREF(replace);
    return result;
}

static PyObject *rp_alias_make(PyObject *globals, PyObject *name, PyObject *filename,
                               int line, PyObject *thunk) {
    if (!PyDict_CheckExact(globals) || !PyUnicode_CheckExact(name) ||
        !PyUnicode_IsIdentifier(name) || !PyUnicode_CheckExact(filename) || line < 1 ||
        !PyCFunction_Check(thunk) || !(PyCFunction_GetFlags(thunk) & METH_NOARGS)) {
        PyErr_SetString(PyExc_TypeError, "invalid stock alias template input");
        return NULL;
    }
    /* 只编译固定模板。外层函数的两个局部变量不进入模块字典；
     * 内层求值器闭包持有 thunk，失败重试、成功缓存完全由原版解释器处理。 */
    PyObject *module = Py_CompileString("def make(p):\n type T = p()\n return T\n",
                                        "<ryupy-alias-factory-v1>", Py_file_input);
    PyObject *outer = NULL, *inner = NULL, *attrs = NULL, *body = NULL;
    PyObject *constants = NULL, *kwargs = NULL, *code = NULL, *fn = NULL, *alias = NULL;
    if (!module) return NULL;
    outer = PyObject_GetAttrString(module, "co_consts");
    if (!outer) goto done;
    if (!PyTuple_CheckExact(outer) || PyTuple_GET_SIZE(outer) != 2 ||
        !PyCode_Check(PyTuple_GET_ITEM(outer, 0)) || PyTuple_GET_ITEM(outer, 1) != Py_None)
        goto mismatch;
    PyObject *factory = PyTuple_GET_ITEM(outer, 0);
    inner = PyObject_GetAttrString(factory, "co_consts");
    if (!inner) goto done;
    if (!PyTuple_CheckExact(inner) || PyTuple_GET_SIZE(inner) != 3 ||
        PyTuple_GET_ITEM(inner, 0) != Py_None || !PyUnicode_CheckExact(PyTuple_GET_ITEM(inner, 1)) ||
        PyUnicode_CompareWithASCIIString(PyTuple_GET_ITEM(inner, 1), "T") != 0 ||
        !PyCode_Check(PyTuple_GET_ITEM(inner, 2))) goto mismatch;

    /* 不拼接标识符、文件名或 RHS，不读私有结构，不手写 opcode。 */
    attrs = Py_BuildValue("{s:O,s:O,s:O,s:i}", "co_name", name, "co_qualname", name,
                          "co_filename", filename, "co_firstlineno", line);
    if (!attrs) goto done;
    body = rp_alias_replace(PyTuple_GET_ITEM(inner, 2), attrs);
    if (!body) goto done;
    constants = PyTuple_Pack(3, Py_None, name, body);
    if (!constants) goto done;
    kwargs = Py_BuildValue("{s:O}", "co_consts", constants);
    if (!kwargs) goto done;
    code = rp_alias_replace(factory, kwargs);
    if (!code) goto done;
    fn = PyFunction_New(code, globals);
    if (fn) alias = PyObject_CallOneArg(fn, thunk);
    goto done;

mismatch:
    PyErr_SetString(PyExc_NotImplementedError, "unsupported stock alias template layout");
done:
    Py_XDECREF(fn);
    Py_XDECREF(code);
    Py_XDECREF(kwargs);
    Py_XDECREF(constants);
    Py_XDECREF(body);
    Py_XDECREF(attrs);
    Py_XDECREF(inner);
    Py_XDECREF(outer);
    Py_DECREF(module);
    return alias;
}
#endif

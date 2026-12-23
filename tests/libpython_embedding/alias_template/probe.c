/* 机械门专用：用无参 C 函数转调手写 Python 对照，不等同于产品 CIL thunk。 */
#include "alias_template.h"

static PyObject *invoke(PyObject *target, PyObject *unused) {
    (void)unused;
    return PyObject_CallNoArgs(target);
}
static PyMethodDef invoke_def = {"_probe_thunk", invoke, METH_NOARGS, NULL};

static PyObject *make(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *globals, *name, *filename, *target;
    int line;
    if (!PyArg_ParseTuple(args, "OOOiO", &globals, &name, &filename, &line, &target)) return NULL;
    if (!PyCallable_Check(target)) {
        PyErr_SetString(PyExc_TypeError, "probe expects callable");
        return NULL;
    }
    PyObject *thunk = PyCFunction_New(&invoke_def, target);
    if (!thunk) return NULL;
    PyObject *alias = rp_alias_make(globals, name, filename, line, thunk);
    Py_DECREF(thunk);
    return alias;
}

static PyMethodDef methods[] = {
    {"make", make, METH_VARARGS, NULL},
    {NULL, NULL, 0, NULL}
};
static struct PyModuleDef definition = {
    PyModuleDef_HEAD_INIT, "alias_probe", NULL, -1, methods, NULL, NULL, NULL, NULL
};
PyMODINIT_FUNC PyInit_alias_probe(void) { return PyModule_Create(&definition); }

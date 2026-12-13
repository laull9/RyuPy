/* 隔离 ABI 试验：只冻结当前宿主已加载的 _io.TextIOWrapper 与标准别名。
 * 必须在隔离启动后、用户模块执行前持 GIL 调用。禁止把此表当成模块导入权限。
 * 试验只覆盖自证来源的不可变堆类型；旧版静态布局不推断，失败不导入其他模块。 */
#include <Python.h>
#include <string.h>

typedef struct {
    PyObject *module, *alias, *type;
} TextLayout;
static TextLayout text_layout;

static int text_aliases_match(PyObject *module, PyObject *alias, PyObject *type) {
    PyObject *modules = PyImport_GetModuleDict();
    return PyModule_CheckExact(module) && PyModule_CheckExact(alias) &&
           PyDict_GetItemString(modules, "_io") == module &&
           PyDict_GetItemString(modules, "io") == alias &&
           PyDict_GetItemString(PyModule_GetDict(module), "TextIOWrapper") == type &&
           PyDict_GetItemString(PyModule_GetDict(alias), "TextIOWrapper") == type;
}

API int rp_cil_lock_text_layout(void) {
    if (PyErr_Occurred() || text_layout.type) return 0;
#if PY_VERSION_HEX == 0x030C0DF0 && !defined(Py_DEBUG) && !defined(Py_GIL_DISABLED)
    if (strncmp(Py_GetVersion(), "3.12.13 ", 8) != 0) return 0;
    PyObject *modules = PyImport_GetModuleDict();
    PyObject *module = PyDict_GetItemString(modules, "_io");
    PyObject *alias = PyDict_GetItemString(modules, "io");
    if (!module || !alias || !PyModule_CheckExact(module) || !PyModule_CheckExact(alias)) return 0;
    /* PBS 3.12.13 的缓存键为 _io，但实际 C 模块定义名是 io；必须同时验证类型所属模块指针。 */
    PyModuleDef *definition = PyModule_GetDef(module);
    if (!definition || !definition->m_name || strcmp(definition->m_name, "io") != 0) return 0;
    PyObject *type = PyDict_GetItemString(PyModule_GetDict(module), "TextIOWrapper");
    if (!type || !PyType_CheckExact(type) || !text_aliases_match(module, alias, type)) return 0;
    PyTypeObject *root = (PyTypeObject *)type;
    if (!PyType_HasFeature(root, Py_TPFLAGS_HEAPTYPE) ||
        !PyType_HasFeature(root, Py_TPFLAGS_IMMUTABLETYPE) ||
        !PyType_HasFeature(root, Py_TPFLAGS_BASETYPE) ||
        strcmp(root->tp_name, "_io.TextIOWrapper") != 0 || PyType_GetModule(root) != module) return 0;
    text_layout = (TextLayout){ Py_NewRef(module), Py_NewRef(alias), Py_NewRef(type) };
    return 1;
#else
    return 0;
#endif
}

/* 只返真实类型的新引用；缓存或属性若已被替换，绝不使用陈旧值或重新探测。 */
API PyObject *rp_cil_text_layout(void) {
    if (PyErr_Occurred() || !text_layout.type ||
        !text_aliases_match(text_layout.module, text_layout.alias, text_layout.type)) return NULL;
    return Py_NewRef(text_layout.type);
}

API void rp_cil_release_text_layout(void) {
    TextLayout held = text_layout;
    text_layout = (TextLayout){0};
    Py_XDECREF(held.type);
    Py_XDECREF(held.alias);
    Py_XDECREF(held.module);
}

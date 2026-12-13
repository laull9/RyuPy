/* 原生符号实验：只在受控 ABI 的私有 shim 内编译。返回值新引用，所有路径持 GIL。 */
#if PY_VERSION_HEX != 0x030C0DF0
#error "native interface ABI requires regular CPython 3.12.13"
#endif
static const char *text_attrs[] = {
    "name", "encode", "decode", "incrementalencoder", "incrementaldecoder", "streamwriter", "streamreader"
};
static const char *text_symbols[] = {
    NULL, "utf_8_encode", "decode", "IncrementalEncoder", "IncrementalDecoder", "StreamWriter", "StreamReader"
};
static struct {
    PyObject *dict, *refs[7];
    PyTypeObject *type;
} text_frame;

/* 仅访问信任域的精确内建字典/字符串；非字符串键不参与任何相等比较。 */
static PyObject *exact_field(PyObject *dict, const char *field) {
    Py_ssize_t pos = 0;
    PyObject *key, *value;
    if (!dict || !PyDict_CheckExact(dict)) return NULL;
    while (PyDict_Next(dict, &pos, &key, &value)) {
        if (PyUnicode_CheckExact(key) && !PyUnicode_CompareWithASCIIString(key, field)) return value;
    }
    return NULL;
}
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
           exact_field(modules, "_io") == module &&
           exact_field(modules, "io") == alias &&
           exact_field(PyModule_GetDict(module), "TextIOWrapper") == type &&
           exact_field(PyModule_GetDict(alias), "TextIOWrapper") == type;
}

static int rp_cil_lock_text_layout(void) {
    if (PyErr_Occurred() || text_layout.type) return 0;
#if PY_VERSION_HEX == 0x030C0DF0 && !defined(Py_DEBUG) && !defined(Py_GIL_DISABLED)
    if (strncmp(Py_GetVersion(), "3.12.13 ", 8) != 0) return 0;
    PyObject *modules = PyImport_GetModuleDict();
    PyObject *module = exact_field(modules, "_io");
    PyObject *alias = exact_field(modules, "io");
    if (!module || !alias || !PyModule_CheckExact(module) || !PyModule_CheckExact(alias)) return 0;
    /* PBS 3.12.13 的缓存键为 _io，但实际 C 模块定义名是 io；必须同时验证类型所属模块指针。 */
    PyModuleDef *definition = PyModule_GetDef(module);
    if (!definition || !definition->m_name || strcmp(definition->m_name, "io") != 0) return 0;
    PyObject *type = exact_field(PyModule_GetDict(module), "TextIOWrapper");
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

static void rp_cil_release_text_layout(void) {
    TextLayout held = text_layout;
    text_layout = (TextLayout){0};
    Py_XDECREF(held.type);
    Py_XDECREF(held.alias);
    Py_XDECREF(held.module);
}
static PyObject *text_owner, *text_facade, *text_lookup;
static int same_lookup(PyObject *m, PyObject *p, PyObject *f) {
    PyObject *modules = PyImport_GetModuleDict();
    return PyModule_CheckExact(m) && PyModule_CheckExact(p) &&
        exact_field(modules, "_codecs") == m &&
        exact_field(modules, "codecs") == p &&
        exact_field(PyModule_GetDict(m), "lookup") == f &&
        exact_field(PyModule_GetDict(p), "lookup") == f;
}
static int lock_lookup(void) {
    if (PyErr_Occurred() || !text_layout.type || text_lookup) return 0;
    PyObject *modules = PyImport_GetModuleDict();
    PyObject *m = exact_field(modules, "_codecs");
    PyObject *p = exact_field(modules, "codecs");
    if (!m || !p || !PyModule_CheckExact(m) || !PyModule_CheckExact(p)) return 0;
    PyModuleDef *def = PyModule_GetDef(m);
    if (!def || !def->m_name || strcmp(def->m_name, "_codecs") || !def->m_methods) return 0;
    PyObject *f = exact_field(PyModule_GetDict(m), "lookup");
    if (!f || !PyCFunction_CheckExact(f) || PyCFunction_GetSelf(f) != m || !same_lookup(m, p, f)) return 0;
    for (PyMethodDef *e = def->m_methods; e->ml_name; ++e) {
        if (strcmp(e->ml_name, "lookup")) continue;
        if (PyCFunction_GetFunction(f) != e->ml_meth || PyCFunction_GetFlags(f) != e->ml_flags) return 0;
        text_owner = Py_NewRef(m); text_facade = Py_NewRef(p); text_lookup = Py_NewRef(f);
        return 1;
    }
    return 0;
}
static void stop_lookup(void) {
    Py_CLEAR(text_lookup); Py_CLEAR(text_facade); Py_CLEAR(text_owner);
}
/* 隔离宿主锁定 CPython 引导期已载入的 UTF-8，不能把动态 text_codec 搜索能力交给用户。 */
static PyObject *text_enc, *text_utf8, *text_cache, *text_codec;
static int cache_matches(void) {
    PyObject *modules = PyImport_GetModuleDict();
    if (!same_lookup(text_owner, text_facade, text_lookup) ||
        exact_field(modules, "encodings") != text_enc ||
        exact_field(modules, "encodings.utf_8") != text_utf8 ||
        exact_field(PyModule_GetDict(text_enc), "_cache") != text_cache ||
        exact_field(text_cache, "utf_8") != text_codec ||
        (PyObject *)Py_TYPE(text_codec) != exact_field(PyModule_GetDict(text_facade), "CodecInfo")) return 0;
    /* 不能在外部调用方已取得对象之后走用户属性、描述符或键的相等钩子。 */
    PyObject *attrs = PyObject_GenericGetDict(text_codec, NULL);
    if (!attrs) return 0;
    int ok = attrs == text_frame.dict && Py_TYPE(text_codec) == text_frame.type &&
        Py_TYPE(text_codec)->tp_getattro == PyObject_GenericGetAttr;
    for (int i = 0; ok && i < 7; ++i) {
        ok = exact_field(attrs, text_attrs[i]) == text_frame.refs[i];
        if (i) {
            PyObject *mod = i == 1 ? text_owner : text_utf8;
            ok = ok && exact_field(PyModule_GetDict(mod), text_symbols[i]) == text_frame.refs[i];
        }
    }
    Py_DECREF(attrs);
    return ok;
}
static void stop_boot_utf8(void) {
    for (int i = 0; i < 7; ++i) Py_CLEAR(text_frame.refs[i]);
    Py_CLEAR(text_frame.dict); Py_CLEAR(text_frame.type);
    Py_CLEAR(text_codec); Py_CLEAR(text_cache); Py_CLEAR(text_utf8); Py_CLEAR(text_enc);
}
static int lock_boot_utf8(void) {
    if (PyErr_Occurred() || !text_lookup || text_codec || !same_lookup(text_owner, text_facade, text_lookup)) return 0;
    PyObject *modules = PyImport_GetModuleDict();
    PyObject *m = exact_field(modules, "encodings");
    PyObject *u = exact_field(modules, "encodings.utf_8");
    if (!m || !u || !PyModule_CheckExact(m) || !PyModule_CheckExact(u)) return 0;
    PyObject *c = exact_field(PyModule_GetDict(m), "_cache");
    if (!c || !PyDict_CheckExact(c)) return 0;
    PyObject *v = exact_field(c, "utf_8");
    if (!v) return 0;
    text_enc = Py_NewRef(m); text_utf8 = Py_NewRef(u); text_cache = Py_NewRef(c); text_codec = Py_NewRef(v);
    text_frame.dict = PyObject_GenericGetDict(text_codec, NULL);
    text_frame.type = (PyTypeObject *)Py_NewRef(Py_TYPE(text_codec));
    if (!text_frame.dict || !PyTuple_Check(text_codec)) return 0;
    for (int i = 0; i < 7; ++i) {
        PyObject *field = exact_field(text_frame.dict, text_attrs[i]);
        if (!field) return 0;
        text_frame.refs[i] = Py_NewRef(field);
    }
    PyObject *name = text_frame.refs[0];
    if (!PyUnicode_CheckExact(name) || PyUnicode_CompareWithASCIIString(name, "utf-8")) return 0;
    if (cache_matches()) {
        PyObject *key = PyUnicode_FromString("utf-8");
        if (key) {
            PyObject *actual = PyObject_CallOneArg(text_lookup, key);
            Py_DECREF(key);
            if (actual) {
                int ok = actual == text_codec;
                Py_DECREF(actual);
                if (ok && cache_matches()) return 1;
            }
        }
    }
    stop_boot_utf8(); return 0;
}
API PyObject *rp_text_utf8(void) {
    if (PyErr_Occurred() || !text_codec || !cache_matches()) return NULL;
    return Py_NewRef(text_codec);
}

static void rp_text_clear(void) {
    stop_boot_utf8(); stop_lookup(); rp_cil_release_text_layout();
}
API int rp_text_freeze(void) {
    if (rp_cil_lock_text_layout() && lock_lookup() && lock_boot_utf8()) return 1;
    rp_text_clear();
    return 0;
}

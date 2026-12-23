/* 独立验证用：同一解释器只冻结两个内部 ABI 值，不导入任何应用包。 */
#define API __attribute__((visibility("default")))
#include "cil_text_layout.h"

static PyObject *owner, *facade, *lookup;
static int same_lookup(PyObject *m, PyObject *p, PyObject *f) {
    PyObject *modules = PyImport_GetModuleDict();
    return PyModule_CheckExact(m) && PyModule_CheckExact(p) &&
        PyDict_GetItemString(modules, "_codecs") == m &&
        PyDict_GetItemString(modules, "codecs") == p &&
        PyDict_GetItemString(PyModule_GetDict(m), "lookup") == f &&
        PyDict_GetItemString(PyModule_GetDict(p), "lookup") == f;
}
API int lock_lookup(void) {
    if (PyErr_Occurred() || !text_layout.type || lookup) return 0;
    PyObject *modules = PyImport_GetModuleDict();
    PyObject *m = PyDict_GetItemString(modules, "_codecs");
    PyObject *p = PyDict_GetItemString(modules, "codecs");
    if (!m || !p || !PyModule_CheckExact(m) || !PyModule_CheckExact(p)) return 0;
    PyModuleDef *def = PyModule_GetDef(m);
    if (!def || !def->m_name || strcmp(def->m_name, "_codecs") || !def->m_methods) return 0;
    PyObject *f = PyDict_GetItemString(PyModule_GetDict(m), "lookup");
    if (!f || !PyCFunction_CheckExact(f) || PyCFunction_GetSelf(f) != m || !same_lookup(m, p, f)) return 0;
    for (PyMethodDef *e = def->m_methods; e->ml_name; ++e) {
        if (strcmp(e->ml_name, "lookup")) continue;
        if (PyCFunction_GetFunction(f) != e->ml_meth || PyCFunction_GetFlags(f) != e->ml_flags) return 0;
        owner = Py_NewRef(m); facade = Py_NewRef(p); lookup = Py_NewRef(f);
        return 1;
    }
    return 0;
}
API PyObject *acquire_lookup(void) {
    if (PyErr_Occurred() || !lookup || !same_lookup(owner, facade, lookup)) return NULL;
    return Py_NewRef(lookup);
}
API void stop_lookup(void) {
    Py_CLEAR(lookup); Py_CLEAR(facade); Py_CLEAR(owner);
}
/* 隔离宿主锁定 CPython 引导期已载入的 UTF-8，不能把动态 codec 搜索能力交给用户。 */
static PyObject *enc, *utf8, *cache, *codec;
static int cache_matches(void) {
    PyObject *modules = PyImport_GetModuleDict();
    if (!same_lookup(owner, facade, lookup) ||
        PyDict_GetItemString(modules, "encodings") != enc ||
        PyDict_GetItemString(modules, "encodings.utf_8") != utf8 ||
        PyDict_GetItemString(PyModule_GetDict(enc), "_cache") != cache ||
        PyDict_GetItemString(cache, "utf_8") != codec ||
        (PyObject *)Py_TYPE(codec) != PyDict_GetItemString(PyModule_GetDict(facade), "CodecInfo")) return 0;
    PyObject *name = PyObject_GetAttrString(codec, "name");
    if (!name) return 0;
    int ok = PyUnicode_CheckExact(name) && !PyUnicode_CompareWithASCIIString(name, "utf-8");
    Py_DECREF(name);
    if (!ok) return 0;
    const char *attrs[] = { "encode","decode","incrementalencoder","incrementaldecoder","streamwriter","streamreader" };
    const char *sym[] = { "utf_8_encode","decode","IncrementalEncoder","IncrementalDecoder","StreamWriter","StreamReader" };
    for (size_t i = 0; i < 6; ++i) {
        PyObject *val = PyObject_GetAttrString(codec, attrs[i]);
        if (!val) return 0;
        ok = val == PyDict_GetItemString(PyModule_GetDict(i ? utf8 : owner), sym[i]);
        Py_DECREF(val);
        if (!ok) return 0;
    }
    return 1;
}
API void stop_boot_utf8(void) {
    Py_CLEAR(codec); Py_CLEAR(cache); Py_CLEAR(utf8); Py_CLEAR(enc);
}
API int lock_boot_utf8(void) {
    if (PyErr_Occurred() || !lookup || codec || !same_lookup(owner, facade, lookup)) return 0;
    PyObject *modules = PyImport_GetModuleDict();
    PyObject *m = PyDict_GetItemString(modules, "encodings");
    PyObject *u = PyDict_GetItemString(modules, "encodings.utf_8");
    if (!m || !u || !PyModule_CheckExact(m) || !PyModule_CheckExact(u)) return 0;
    PyObject *c = PyDict_GetItemString(PyModule_GetDict(m), "_cache");
    if (!c || !PyDict_CheckExact(c)) return 0;
    PyObject *v = PyDict_GetItemString(c, "utf_8");
    if (!v) return 0;
    enc = Py_NewRef(m); utf8 = Py_NewRef(u); cache = Py_NewRef(c); codec = Py_NewRef(v);
    if (cache_matches()) {
        PyObject *key = PyUnicode_FromString("utf-8");
        if (key) {
            PyObject *actual = PyObject_CallOneArg(lookup, key);
            Py_DECREF(key);
            if (actual) {
                int ok = actual == codec;
                Py_DECREF(actual);
                if (ok && cache_matches()) return 1;
            }
        }
    }
    stop_boot_utf8(); return 0;
}
API PyObject *acquire_boot_utf8(void) {
    if (PyErr_Occurred() || !codec || !cache_matches()) return NULL;
    return Py_NewRef(codec);
}

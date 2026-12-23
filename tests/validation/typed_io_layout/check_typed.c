/* 只在独立子进程中运行；初始化和切换都在持 GIL 的主线程。 */
#include <assert.h>
#include <Python.h>
#define API __attribute__((visibility("default")))
#include "text_utf8.h"

static void changed(PyObject *dict, const char *key, PyObject *(*read_owned)(void)) {
    PyObject *old = Py_NewRef(PyDict_GetItemString(dict, key));
    assert(PyDict_SetItemString(dict, key, Py_None) == 0);
    assert(!read_owned() && !PyErr_Occurred());
    assert(PyDict_DelItemString(dict, key) == 0);
    assert(!read_owned() && !PyErr_Occurred());
    assert(PyDict_SetItemString(dict, key, old) == 0);
    Py_DECREF(old);
    PyObject *check = read_owned();
    assert(check != NULL);
    Py_DECREF(check);
}

int main(int argc, char **argv) {
    assert(argc == 2);
    PyPreConfig pre;
    PyPreConfig_InitIsolatedConfig(&pre);
    pre.utf8_mode = 1;
    assert(!PyStatus_Exception(Py_PreInitialize(&pre)));
    PyConfig cfg;
    PyConfig_InitIsolatedConfig(&cfg);
    cfg.site_import = 0; cfg.write_bytecode = 0;
    assert(!PyStatus_Exception(PyConfig_SetBytesString(&cfg, &cfg.stdio_encoding, "utf-8")));
    assert(!PyStatus_Exception(PyConfig_SetBytesString(&cfg, &cfg.home, argv[1])));
    assert(!PyStatus_Exception(Py_InitializeFromConfig(&cfg)));
    PyConfig_Clear(&cfg);
    assert(rp_text_freeze());
    changed(PyImport_GetModuleDict(), "_io", rp_cil_text_layout);
    changed(PyModule_GetDict(text_layout.alias), "TextIOWrapper", rp_cil_text_layout);
    changed(PyModule_GetDict(text_layout.module), "TextIOWrapper", rp_cil_text_layout);
    changed(PyImport_GetModuleDict(), "_codecs", rp_text_utf8);
    changed(PyModule_GetDict(text_owner), "lookup", rp_text_utf8);
    changed(PyModule_GetDict(text_facade), "lookup", rp_text_utf8);
    changed(PyImport_GetModuleDict(), "encodings.utf_8", rp_text_utf8);
    changed(PyModule_GetDict(text_utf8), "decode", rp_text_utf8);
    changed(PyModule_GetDict(text_enc), "_cache", rp_text_utf8);
    changed(text_cache, "utf_8", rp_text_utf8);
    for (int i=0; i<7; ++i) changed(text_frame.dict, text_attrs[i], rp_text_utf8);
    PyErr_SetString(PyExc_ValueError, "pending");
    assert(!rp_cil_text_layout() && !rp_text_utf8());
    assert(PyErr_ExceptionMatches(PyExc_ValueError));
    PyErr_Clear();
    Py_ssize_t n_type = Py_REFCNT(text_layout.type), n_codec = Py_REFCNT(text_codec);
    for (int i = 0; i < 1000; ++i) {
        PyObject *t = rp_cil_text_layout(), *c = rp_text_utf8();
        assert(t == text_layout.type && c == text_codec);
        Py_DECREF(t); Py_DECREF(c);
    }
    assert(Py_REFCNT(text_layout.type) == n_type && Py_REFCNT(text_codec) == n_codec);
    rp_text_clear();
    assert(!rp_cil_text_layout() && !rp_text_utf8());
    return Py_FinalizeEx() < 0;
}

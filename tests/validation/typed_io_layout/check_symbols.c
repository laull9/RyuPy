/* 只在独立子进程中运行；初始化和切换都在持 GIL 的主线程。 */
#include <assert.h>
#include "abi.c"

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
    assert(rp_cil_lock_text_layout());
    assert(lock_lookup());
    assert(lock_boot_utf8());
    changed(PyImport_GetModuleDict(), "_io", rp_cil_text_layout);
    changed(PyModule_GetDict(text_layout.alias), "TextIOWrapper", rp_cil_text_layout);
    changed(PyModule_GetDict(text_layout.module), "TextIOWrapper", rp_cil_text_layout);
    changed(PyImport_GetModuleDict(), "_codecs", acquire_boot_utf8);
    changed(PyModule_GetDict(owner), "lookup", acquire_boot_utf8);
    changed(PyModule_GetDict(facade), "lookup", acquire_boot_utf8);
    changed(PyImport_GetModuleDict(), "encodings.utf_8", acquire_boot_utf8);
    changed(PyModule_GetDict(utf8), "decode", acquire_boot_utf8);
    changed(PyModule_GetDict(enc), "_cache", acquire_boot_utf8);
    changed(cache, "utf_8", acquire_boot_utf8);
    PyErr_SetString(PyExc_ValueError, "pending");
    assert(!rp_cil_text_layout() && !acquire_lookup() && !acquire_boot_utf8());
    assert(PyErr_ExceptionMatches(PyExc_ValueError));
    PyErr_Clear();
    Py_ssize_t n_type = Py_REFCNT(text_layout.type), n_codec = Py_REFCNT(codec);
    for (int i = 0; i < 1000; ++i) {
        PyObject *t = rp_cil_text_layout(), *c = acquire_boot_utf8();
        assert(t == text_layout.type && c == codec);
        Py_DECREF(t); Py_DECREF(c);
    }
    assert(Py_REFCNT(text_layout.type) == n_type && Py_REFCNT(codec) == n_codec);
    stop_boot_utf8(); stop_lookup(); rp_cil_release_text_layout();
    assert(!rp_cil_text_layout() && !acquire_lookup() && !acquire_boot_utf8());
    return Py_FinalizeEx() < 0;
}

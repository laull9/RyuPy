/* Linux x64 私有目录实验。诊断进程只查装载身份，绝不初始化第二个解释器。 */
#define _GNU_SOURCE
#include <assert.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

typedef const char *(*get_version)(void);

static void *load(const char *path, int mode) {
    void *result = dlopen(path, mode);
    if (!result) { fprintf(stderr, "%s\n", dlerror()); exit(7); }
    return result;
}

static void verify_mapping(void *symbol, const char *expected) {
    Dl_info place;
    struct stat file, origin;
    assert(symbol && dladdr(symbol, &place) && place.dli_fname);
    assert(!stat(place.dli_fname, &file) && !stat(expected, &origin));
    assert(file.st_dev == origin.st_dev && file.st_ino == origin.st_ino);
}

int main(int argc, char **argv) {
    /* 参数为绝对路径：SONAME、普通别名、宿主桥、稳定 ABI、插件、顺序。 */
    assert(argc == 7 && !dlsym(RTLD_DEFAULT, "Py_GetVersion"));
    int reverse = !strcmp(argv[6], "alias-first");
    assert(reverse || !strcmp(argv[6], "canonical-first"));
    const char *first = argv[1 + reverse], *second = argv[2 - reverse];
    void *a = load(first, RTLD_NOW | RTLD_GLOBAL);
    get_version version = (get_version)dlsym(a, "Py_GetVersion");
    assert(version && !strncmp(version(), "3.12.13 ", 8));
    verify_mapping(version, first);
    assert(a == load("libpython3.12.so.1.0", RTLD_NOLOAD | RTLD_NOW));
    void *shim = load(argv[3], RTLD_NOW | RTLD_LOCAL);
    verify_mapping(dlsym(shim, "rp_start"), argv[3]);
    void *stable = load(argv[4], RTLD_NOW | RTLD_LOCAL);
    void *consumer = load(argv[5], RTLD_NOW | RTLD_LOCAL);
    assert(dlsym(shim, "Py_GetVersion") == version);
    assert(dlsym(stable, "Py_GetVersion") == version);
    get_version linked = (get_version)dlsym(consumer, "linked_version");
    assert(linked && linked() == version());
    void *b = load(second, RTLD_NOW | RTLD_LOCAL);
    struct stat x, y;
    assert(!stat(first, &x) && !stat(second, &y));
    int same = x.st_ino == y.st_ino && x.st_dev == y.st_dev;
    assert((a == b) == same);
    const char *names[] = {"Py_GetVersion", "Py_InitializeFromConfig", "Py_FinalizeEx", "PyConfig_Clear"};
    for (size_t i = 0; i < sizeof names / sizeof *names; ++i) {
        void *p = dlsym(a, names[i]), *q = dlsym(b, names[i]);
        verify_mapping(p, first); verify_mapping(q, second);
        assert((p == q) == same);
    }
    puts(same ? "single" : "duplicate");
    return 0;
}

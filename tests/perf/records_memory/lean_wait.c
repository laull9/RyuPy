// Linux 内存专用：先 exec 到小进程，再 fork 目标；只读第二层 wait4，不能当时间数据。
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 3 || argv[2][0] != '/') return 2;
    pid_t child = fork();
    if (child < 0) return 3;
    if (child == 0) {
        execv(argv[2], argv + 2);
        _exit(127);
    }
    struct rusage usage;
    int status;
    pid_t result;
    do {
        result = wait4(child, &status, 0, &usage);
    } while (result < 0 && errno == EINTR);
    if (result != child || !WIFEXITED(status) || WEXITSTATUS(status) != 0) return 4;
    // 未成功的进程不能产生测量记录。此值包含已等待的后代，绝不是并发总和。
    FILE *out = fopen(argv[1], "wx");
    if (!out) return 5;
    if (fprintf(out, "%ld\n", usage.ru_maxrss) < 0 || fclose(out)) return 6;
    return 0;
}

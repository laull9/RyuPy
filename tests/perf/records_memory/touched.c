// 已知驻留体积的校准目标：同一程序可不分配、触页，或同时保有父子两个工作集。
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile unsigned char *touch(size_t mib) {
    size_t n = mib * 1024 * 1024;
    volatile unsigned char *p = malloc(n);
    if (!p) exit(3);
    for (size_t i = 0; i < n; i += 4096) p[i] = 73;
    return p;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "noop")) return 0;
    if (!strcmp(argv[1], "killed")) return raise(SIGTERM);
    int tree = !strcmp(argv[1], "tree");
    if (!tree && strcmp(argv[1], "small") && strcmp(argv[1], "large")) return 2;
    // 先 fork，再分别写入独立物理页；就绪信号和 waitpid确保两个工作集确实重叠。
    if (tree) {
        int fd[2], status;
        if (pipe(fd)) return 4;
        pid_t pid = fork();
        if (pid < 0) return 5;
        if (pid == 0) {
            close(fd[1]);
            char ready;
            if (read(fd[0], &ready, 1) != 1) return 6;
            volatile unsigned char *p = touch(64);
            usleep(30000);
            return p[0] != 73;
        }
        close(fd[0]);
        volatile unsigned char *p = touch(32);
        if (write(fd[1], "r", 1) != 1 || waitpid(pid, &status, 0) != pid) return 7;
        return !WIFEXITED(status) || WEXITSTATUS(status) || p[0] != 73;
    }
    volatile unsigned char *p = touch(!strcmp(argv[1], "small") ? 16 : 64);
    usleep(30000);
    return p[0] != 73;
}

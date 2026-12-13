/* 仅供 Linux x64 独立诊断进程；主线程 CPU 时钟。只保存本 ELF 的相对 PC，不读栈或参数。 */
#define _GNU_SOURCE
#include <errno.h>
#include <link.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>

enum { MAX = 32768 };
typedef _Atomic unsigned long word;
_Static_assert(ATOMIC_LONG_LOCK_FREE == 2 && sizeof(word) == 8, "need Linux x86-64");
static word bias, start, end, count, invalid, samples[MAX][3];
static timer_t timer;
static int fd;
static unsigned long period, initial;
static struct sigaction prior;
static struct rusage thread_before;
static const char token = 'P';

static unsigned long now(clockid_t clk) {
    struct timespec t;
    if (clock_gettime(clk, &t)) { invalid = 1; return 0; }
    return t.tv_sec * 1000000000ul + t.tv_nsec;
}

static void sample(int signo, siginfo_t *info, void *context) {
    int saved = errno;
    unsigned long i = count;
    if (signo != SIGPROF || info->si_code != SI_TIMER || info->si_value.sival_ptr != &token ||
        i >= MAX || info->si_overrun < 0) {
        invalid = 1;
    } else {
        uintptr_t pc = ((ucontext_t *)context)->uc_mcontext.gregs[REG_RIP];
        samples[i][0] = now(CLOCK_MONOTONIC);
        samples[i][1] = pc >= start && pc < end ? pc - bias : 0;
        samples[i][2] = (unsigned)info->si_overrun;
        count = i + 1;
    }
    errno = saved;
}

static int executable(struct dl_phdr_info *image, size_t size, void *unused) {
    (void)size; (void)unused;
    if (*image->dlpi_name) return 0;
    bias = image->dlpi_addr;
    for (int i = 0; i < image->dlpi_phnum; ++i) {
        const ElfW(Phdr) *seg = image->dlpi_phdr + i;
        if (seg->p_type == PT_LOAD && (seg->p_flags & PF_X)) {
            if (end) _exit(120);
            start = bias + seg->p_vaddr;
            end = start + seg->p_memsz;
        }
    }
    return 1;
}

__attribute__((constructor)) static void begin(void) {
    struct stat st;
    struct itimerval old;
    sigset_t mask, pending;
    const char *arg = getenv("CPU_RECEIPT_FD"), *interval = getenv("CPU_PERIOD_NS");
    if (!arg || !interval) _exit(121);
    fd = atoi(arg);
    period = strtoul(interval, NULL, 10);
    if (fd < 3 || fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_nlink || st.st_size ||
        (period != 3997000 && period != 7019000) || getpid() != gettid() ||
        !dl_iterate_phdr(executable, NULL) || end <= start ||
        sigprocmask(SIG_SETMASK, NULL, &mask) || sigismember(&mask, SIGPROF) ||
        sigpending(&pending) || sigismember(&pending, SIGPROF) ||
        getitimer(ITIMER_PROF, &old) || old.it_value.tv_sec || old.it_value.tv_usec ||
        sigaction(SIGPROF, NULL, &prior) || prior.sa_handler != SIG_DFL) _exit(122);
    struct sigaction action = {.sa_sigaction=sample, .sa_flags=SA_SIGINFO | SA_RESTART};
    sigemptyset(&action.sa_mask);
    struct sigevent event = {.sigev_notify=SIGEV_THREAD_ID, .sigev_signo=SIGPROF,
                             .sigev_value.sival_ptr=(void *)&token, ._sigev_un._tid=gettid()};
    struct itimerspec repeat = {.it_interval.tv_nsec=(long)period, .it_value.tv_nsec=(long)period};
    if (sigaction(SIGPROF, &action, NULL) || timer_create(CLOCK_THREAD_CPUTIME_ID, &event, &timer) ||
        getrusage(RUSAGE_THREAD, &thread_before)) _exit(123);
    initial = now(CLOCK_THREAD_CPUTIME_ID);
    if (timer_settime(timer, 0, &repeat, NULL)) _exit(124);
}

static unsigned long micros(struct timeval v) { return v.tv_sec * 1000000ul + v.tv_usec; }

__attribute__((destructor)) static void finish(void) {
    sigset_t block, old, pending;
    sigemptyset(&block);
    sigaddset(&block, SIGPROF);
    struct sigaction actual;
    struct rusage latest;
    if (getpid() != gettid() || sigprocmask(SIG_BLOCK, &block, &old) || sigismember(&old, SIGPROF) ||
        sigaction(SIGPROF, NULL, &actual) || !(actual.sa_flags & SA_SIGINFO) ||
        actual.sa_sigaction != sample || timer_delete(timer) || sigpending(&pending) ||
        sigismember(&pending, SIGPROF) || sigaction(SIGPROF, &prior, NULL) ||
        sigprocmask(SIG_SETMASK, &old, NULL) || getrusage(RUSAGE_THREAD, &latest)) _exit(125);
    unsigned long header[] = {0x5301, getpid(), period, count, now(CLOCK_THREAD_CPUTIME_ID) - initial,
        micros(latest.ru_utime) - micros(thread_before.ru_utime),
        micros(latest.ru_stime) - micros(thread_before.ru_stime), start - bias, end - bias};
    size_t bytes = count * sizeof(samples[0]);
    if (invalid || write(fd, header, sizeof(header)) != sizeof(header) ||
        write(fd, samples, bytes) != (ssize_t)bytes || close(fd)) _exit(126);
}

/* Original low-floor RSS supervisor with independent actual wall/user/system observations.
 * No privileged access, no changed cgroups, no qualification or performance ratio by itself.
 */
#define _GNU_SOURCE
#include <sys/types.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <spawn.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sched.h>
#include <time.h>

extern char **environ;
static void fail(const char *msg) { perror(msg); exit(2); }
static long status_kib(const char *key) {
    FILE *f = fopen("/proc/self/status", "r");
    if (!f) fail("status");
    char line[512]; long value=-1;
    while (fgets(line,sizeof line,f)) {
        if (strncmp(line,key,strlen(key))==0 && sscanf(line+strlen(key),"%ld kB",&value)==1) break;
    }
    fclose(f);
    if(value<0) {fprintf(stderr,"missing status %s\n",key);exit(2);}
    return value;
}
static long self_peak(void) {
    struct rusage u;
    if(getrusage(RUSAGE_SELF,&u)!=0)fail("getrusage");
    return u.ru_maxrss;
}
static size_t mib_arg(const char *raw) {
    char *end=NULL;
    errno=0;unsigned long x=strtoul(raw,&end,10);
    if(errno || end==raw || *end || x>128) {fprintf(stderr,"invalid MiB\n");exit(2);}
    return (size_t)x*1024u*1024u;
}
static void *touch(size_t bytes) {
    if(!bytes)return NULL;
    long p=sysconf(_SC_PAGESIZE);if(p<=0||bytes%(size_t)p)fail("page size");
    volatile unsigned char *mem=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(mem==MAP_FAILED)fail("mmap");
    for(size_t i=0;i<bytes;i+=(size_t)p)mem[i]=0xa5;
    if(mem[bytes-(size_t)p]!=0xa5)fail("touch");
    return (void*)mem;
}
static void release(void *p,size_t n){if(p&&munmap(p,n)!=0)fail("munmap");}
static void checked(int rc,const char *msg){if(rc){errno=rc;fail(msg);}}
static volatile sig_atomic_t timed_out;
static void on_alarm(int sig){(void)sig;timed_out=1;}
static int run_actual(int argc,char **argv){
    if(argc<6){fprintf(stderr,"missing actual argv\n");return 2;}
    long pre=self_peak(),pre_hwm=status_kib("VmHWM:");
    if(pre>8192||pre_hwm>8192){fprintf(stderr,"actual supervisor floor refused %ld/%ld KiB\n",pre,pre_hwm);return 75;}
    cpu_set_t cpus;CPU_ZERO(&cpus);
    if(sched_getaffinity(0,sizeof cpus,&cpus)!=0)fail("affinity");
    int core=-1;for(int i=0;i<CPU_SETSIZE;i++)if(CPU_ISSET(i,&cpus)){if(core!=-1){fprintf(stderr,"RSS supervisor not single core\n");return 75;}core=i;}
    if(core<0)return 75;
    if(chdir(argv[2])!=0)fail("actual cwd");
    posix_spawn_file_actions_t actions;posix_spawnattr_t attr;
    checked(posix_spawn_file_actions_init(&actions),"file_actions_init");
    checked(posix_spawn_file_actions_addopen(&actions,STDIN_FILENO,"/dev/null",O_RDONLY,0),"stdin");
    checked(posix_spawn_file_actions_addopen(&actions,STDOUT_FILENO,argv[3],O_CREAT|O_EXCL|O_WRONLY,0600),"stdout");
    checked(posix_spawn_file_actions_addopen(&actions,STDERR_FILENO,argv[4],O_CREAT|O_EXCL|O_WRONLY,0600),"stderr");
    checked(posix_spawnattr_init(&attr),"spawn attr");
    checked(posix_spawnattr_setflags(&attr,POSIX_SPAWN_SETPGROUP),"spawn flags");
    checked(posix_spawnattr_setpgroup(&attr,0),"spawn pgroup");
    struct timespec start,end;if(clock_gettime(CLOCK_MONOTONIC,&start)!=0)fail("clock start");
    pid_t pid;checked(posix_spawn(&pid,argv[5],&actions,&attr,&argv[5],environ),"actual spawn");
    checked(posix_spawnattr_destroy(&attr),"destroy attr");checked(posix_spawn_file_actions_destroy(&actions),"destroy actions");
    struct sigaction sa;memset(&sa,0,sizeof sa);sa.sa_handler=on_alarm;
    if(sigaction(SIGALRM,&sa,NULL)!=0)fail("alarm handler");
    alarm(180);int status;struct rusage u;pid_t got;
    do {got=wait4(pid,&status,0,&u);if(timed_out){kill(-pid,SIGKILL);if(got<0)wait4(pid,&status,0,&u);fprintf(stderr,"RSS actual child timeout\n");return 75;}}while(got<0&&errno==EINTR);
    alarm(0);
    if(clock_gettime(CLOCK_MONOTONIC,&end)!=0)fail("clock end");
    if(got!=pid)fail("actual wait4");
    long after=self_peak(),after_hwm=status_kib("VmHWM:");
    int exit_status=WIFEXITED(status)?WEXITSTATUS(status):-1;
    errno=0;int group_empty=(kill(-pid,0)<0&&errno==ESRCH);
    printf("{\"record\":\"actual\",\"pid\":%ld,\"child_pid\":%ld,\"core\":%d,\"parent_pre_ru_kib\":%ld,\"parent_pre_hwm_kib\":%ld,\"parent_post_ru_kib\":%ld,\"parent_post_hwm_kib\":%ld,\"hwm_kib\":%ld,\"wall_us\":%.3f,\"user_us\":%lld,\"sys_us\":%lld,\"exit\":%d,\"group_empty\":%s}\n",
       (long)getpid(),(long)pid,core,pre,pre_hwm,after,after_hwm,u.ru_maxrss,
       (double)(end.tv_sec-start.tv_sec)*1e6+(double)(end.tv_nsec-start.tv_nsec)/1000,
       (long long)u.ru_utime.tv_sec*1000000+u.ru_utime.tv_usec,
       (long long)u.ru_stime.tv_sec*1000000+u.ru_stime.tv_usec,exit_status,group_empty?"true":"false");
    fflush(stdout);
    return (exit_status==0&&group_empty&&after<=8192&&after_hwm<=8192)?0:75;
}
int main(int argc,char **argv) {
    if(argc>=2&&strcmp(argv[1],"run")==0)return run_actual(argc,argv);
    if(argc==3&&strcmp(argv[1],"child")==0) {
        size_t bytes=mib_arg(argv[2]); long pre=self_peak(),pre_hwm=status_kib("VmHWM:");
        void *memory=touch(bytes);
        long peak=self_peak(),hwm=status_kib("VmHWM:"),rss=status_kib("VmRSS:");
        printf("{\"record\":\"child\",\"pid\":%ld,\"mib\":%zu,\"page_size\":%ld,\"pre_ru_kib\":%ld,\"pre_hwm_kib\":%ld,\"post_ru_kib\":%ld,\"post_hwm_kib\":%ld,\"post_rss_kib\":%ld,\"touched_bytes\":%zu}\n",
          (long)getpid(),bytes/(1024u*1024u),sysconf(_SC_PAGESIZE),pre,pre_hwm,peak,hwm,rss,bytes);
        fflush(stdout);release(memory,bytes);return 0;
    }
    if(argc!=4||strcmp(argv[1],"parent")){fprintf(stderr,"usage parent parentMiB childMiB\n");return 2;}
    size_t parent_bytes=mib_arg(argv[2]),child_bytes=mib_arg(argv[3]);
    char full[PATH_MAX];if(!realpath(argv[0],full))fail("realpath");
    long pre=self_peak(),pre_hwm=status_kib("VmHWM:");
    void *memory=touch(parent_bytes);
    long parent_peak=self_peak(),parent_hwm=status_kib("VmHWM:");
    char *child_argv[]={full,"child",argv[3],NULL};
    pid_t pid;
    int rc=posix_spawn(&pid,full,NULL,NULL,child_argv,environ);
    if(rc){errno=rc;fail("posix_spawn");}
    int status;struct rusage u;pid_t got;
    do {got=wait4(pid,&status,0,&u);}while(got<0&&errno==EINTR);
    if(got!=pid || !WIFEXITED(status)||WEXITSTATUS(status)!=0)fail("wait4 child");
    printf("{\"record\":\"parent\",\"pid\":%ld,\"child_pid\":%ld,\"parent_mib\":%zu,\"child_mib\":%zu,\"parent_pre_ru_kib\":%ld,\"parent_pre_hwm_kib\":%ld,\"parent_peak_kib\":%ld,\"parent_hwm_kib\":%ld,\"child_wait4_kib\":%ld,\"exit\":%d}\n",
       (long)getpid(),(long)pid,parent_bytes/(1024u*1024u),child_bytes/(1024u*1024u),pre,pre_hwm,parent_peak,parent_hwm,u.ru_maxrss,WEXITSTATUS(status));
    fflush(stdout);release(memory,parent_bytes);return 0;
}

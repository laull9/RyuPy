/* Native own-process RSS method qualification, not an application benchmark.
 * No privileged access, no changed cgroups, no timing or performance ratio.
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
    pid_t pid;checked(posix_spawn(&pid,argv[5],&actions,&attr,&argv[5],environ),"actual spawn");
    checked(posix_spawnattr_destroy(&attr),"destroy attr");checked(posix_spawn_file_actions_destroy(&actions),"destroy actions");
    struct sigaction sa;memset(&sa,0,sizeof sa);sa.sa_handler=on_alarm;
    if(sigaction(SIGALRM,&sa,NULL)!=0)fail("alarm handler");
    alarm(180);int status;struct rusage u;pid_t got;
    do {got=wait4(pid,&status,0,&u);if(timed_out){kill(-pid,SIGKILL);if(got<0)wait4(pid,&status,0,&u);fprintf(stderr,"RSS actual child timeout\n");return 75;}}while(got<0&&errno==EINTR);
    alarm(0);
    if(got!=pid)fail("actual wait4");
    long after=self_peak(),after_hwm=status_kib("VmHWM:");
    int exit_status=WIFEXITED(status)?WEXITSTATUS(status):-1;
    errno=0;int group_empty=(kill(-pid,0)<0&&errno==ESRCH);
    printf("{\"record\":\"actual\",\"pid\":%ld,\"child_pid\":%ld,\"core\":%d,\"parent_pre_ru_kib\":%ld,\"parent_pre_hwm_kib\":%ld,\"parent_post_ru_kib\":%ld,\"parent_post_hwm_kib\":%ld,\"hwm_kib\":%ld,\"exit\":%d,\"group_empty\":%s}\n",
       (long)getpid(),(long)pid,core,pre,pre_hwm,after,after_hwm,u.ru_maxrss,exit_status,group_empty?"true":"false");
    fflush(stdout);
    return (exit_status==0&&group_empty&&after<=8192&&after_hwm<=8192)?0:75;
}
static int read_rollup(pid_t pid,FILE *samples,long seq) {
    char pathname[96];snprintf(pathname,sizeof pathname,"/proc/%ld/smaps_rollup",(long)pid);
    FILE *f=fopen(pathname,"r");if(!f)return errno;
    const char *keys[]={"Rss","Pss","Pss_Anon","Pss_File","Pss_Shmem","Anonymous","Private_Clean","Private_Dirty","Shared_Clean","Shared_Dirty","Swap","SwapPss"};
    long vals[sizeof keys/sizeof keys[0]];for(size_t i=0;i<sizeof vals/sizeof vals[0];i++)vals[i]=-1;
    char line[512],key[64];long value;
    while(fgets(line,sizeof line,f)) {
        if(sscanf(line,"%63[^:]: %ld kB",key,&value)==2){
            for(size_t i=0;i<sizeof keys/sizeof keys[0];i++)if(strcmp(key,keys[i])==0){vals[i]=value;break;}
        }
    }
    int err=ferror(f)?(errno?errno:EIO):0;fclose(f);if(err)return err;
    if(vals[0]<0||vals[1]<0||vals[5]<0)return EINVAL;
    struct timespec now;if(clock_gettime(CLOCK_MONOTONIC,&now)!=0)return errno;
    fprintf(samples,"{\"seq\":%ld,\"pid\":%ld,\"monotonic_ns\":%lld",seq,(long)pid,(long long)now.tv_sec*1000000000LL+now.tv_nsec);
    for(size_t i=0;i<sizeof keys/sizeof keys[0];i++)if(vals[i]>=0)fprintf(samples,",\"%s\":%ld",keys[i],vals[i]);
    fputs("}\n",samples);if(fflush(samples)!=0)return errno;
    return 0;
}
static int run_sample(int argc,char **argv){
    if(argc<7){fprintf(stderr,"missing sample argv\n");return 2;}
    long pre=self_peak(),pre_hwm=status_kib("VmHWM:");
    if(pre>8192||pre_hwm>8192){fprintf(stderr,"sample supervisor floor refused\n");return 75;}
    if(chdir(argv[2])!=0)fail("sample cwd");
    int sample_fd=open(argv[5],O_WRONLY|O_CREAT|O_EXCL,0600);if(sample_fd<0)fail("sample file");
    FILE *samples=fdopen(sample_fd,"w");if(!samples)fail("sample fdopen");
    posix_spawn_file_actions_t actions;posix_spawnattr_t attr;
    checked(posix_spawn_file_actions_init(&actions),"file_actions_init");
    checked(posix_spawn_file_actions_addopen(&actions,STDIN_FILENO,"/dev/null",O_RDONLY,0),"stdin");
    checked(posix_spawn_file_actions_addopen(&actions,STDOUT_FILENO,argv[3],O_CREAT|O_EXCL|O_WRONLY,0600),"stdout");
    checked(posix_spawn_file_actions_addopen(&actions,STDERR_FILENO,argv[4],O_CREAT|O_EXCL|O_WRONLY,0600),"stderr");
    checked(posix_spawnattr_init(&attr),"spawn attr");checked(posix_spawnattr_setflags(&attr,POSIX_SPAWN_SETPGROUP),"spawn flags");checked(posix_spawnattr_setpgroup(&attr,0),"spawn pgroup");
    pid_t pid;checked(posix_spawn(&pid,argv[6],&actions,&attr,&argv[6],environ),"sample spawn");
    checked(posix_spawnattr_destroy(&attr),"destroy attr");checked(posix_spawn_file_actions_destroy(&actions),"destroy actions");
    struct sigaction sa;memset(&sa,0,sizeof sa);sa.sa_handler=on_alarm;
    if(sigaction(SIGALRM,&sa,NULL)!=0)fail("alarm handler");
    alarm(180);
    long seq=0;int sample_error=0;int terminal_esrch=0;
    for(;;){
        siginfo_t info;memset(&info,0,sizeof info);
        if(waitid(P_PID,pid,&info,WEXITED|WNOHANG|WNOWAIT)!=0){if(errno==EINTR&&timed_out)break;fail("sample waitid");}
        if(info.si_pid==pid||timed_out)break;
        int rc=read_rollup(pid,samples,seq);
        if(rc){
            sample_error=rc; // Preserve the actual original errno in the receipt.
            if(rc==ESRCH){
                // Only an exact own child naturally reaching normal exit in
                // the bounded terminal window may explain ESRCH. Never read
                // /proc again after it. Other errors are never accepted.
                struct timespec begin,now,delay={0,1000000};
                if(clock_gettime(CLOCK_MONOTONIC,&begin)==0){
                    for(;;){
                        memset(&info,0,sizeof info);
                        if(waitid(P_PID,pid,&info,WEXITED|WNOHANG|WNOWAIT)!=0)break;
                        if(info.si_pid==pid){
                            if(info.si_code==CLD_EXITED&&info.si_status==0)terminal_esrch=1;
                            break;
                        }
                        if(timed_out||clock_gettime(CLOCK_MONOTONIC,&now)!=0)break;
                        long long elapsed=(now.tv_sec-begin.tv_sec)*1000000000LL+(now.tv_nsec-begin.tv_nsec);
                        if(elapsed>=100000000LL)break;
                        nanosleep(&delay,NULL);
                    }
                }
            }
            break;
        }
        ++seq;
        struct timespec delay={0,10000000};nanosleep(&delay,NULL);
    }
    if(fclose(samples)!=0)fail("sample fclose");
    int status;struct rusage u;pid_t got;
    if(timed_out){kill(-pid,SIGKILL);wait4(pid,&status,0,&u);return 75;}
    do {got=wait4(pid,&status,0,&u);if(timed_out){kill(-pid,SIGKILL);if(got<0)wait4(pid,&status,0,&u);return 75;}}while(got<0&&errno==EINTR);
    alarm(0);if(got!=pid)fail("sample wait4");
    long after=self_peak(),after_hwm=status_kib("VmHWM:");
    int exit_status=WIFEXITED(status)?WEXITSTATUS(status):-1;
    errno=0;int group_empty=(kill(-pid,0)<0&&errno==ESRCH);
    printf("{\"record\":\"sampled_child\",\"pid\":%ld,\"child_pid\":%ld,\"parent_pre_ru_kib\":%ld,\"parent_pre_hwm_kib\":%ld,\"parent_post_ru_kib\":%ld,\"parent_post_hwm_kib\":%ld,\"hwm_kib\":%ld,\"samples\":%ld,\"sample_error_errno\":%d,\"terminal_esrch_exit_proven\":%s,\"exit\":%d,\"group_empty\":%s}\n",
        (long)getpid(),(long)pid,pre,pre_hwm,after,after_hwm,u.ru_maxrss,seq,sample_error,terminal_esrch?"true":"false",exit_status,group_empty?"true":"false");
    fflush(stdout);
    return (exit_status==0&&group_empty&&after<=8192&&after_hwm<=8192&&(sample_error==0||(sample_error==ESRCH&&terminal_esrch))&&seq>0)?0:75;
}
int main(int argc,char **argv) {
    if(argc>=2&&strcmp(argv[1],"sample")==0)return run_sample(argc,argv);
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

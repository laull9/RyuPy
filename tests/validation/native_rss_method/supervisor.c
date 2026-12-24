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
int main(int argc,char **argv) {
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

// 单被测进程的高水位；不累计其他进程，不请求任何计时数据。
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
int main(int argc,char**argv){if(argc<3)return 110;int fd=open(argv[1],O_WRONLY|O_CREAT|O_EXCL,0600);if(fd<0)return 111;pid_t p=fork();if(p<0)return 112;if(p==0){close(fd);execv(argv[2],argv+2);_exit(113);}int s;struct rusage u;if(wait4(p,&s,0,&u)!=p)return 114;if(dprintf(fd,"%ld\n",u.ru_maxrss)<0||close(fd)<0)return 115;return WIFEXITED(s)?WEXITSTATUS(s):116;}

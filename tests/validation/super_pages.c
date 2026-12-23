// 已知页占用的正向标尺，独立于受测程序。
#include <stdlib.h>
#include <sys/mman.h>
int main(int n,char**v){if(n!=2)return 1;size_t size=(size_t)atoi(v[1])<<20;volatile unsigned char*p=mmap(0,size,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);if(p==MAP_FAILED)return 2;for(size_t i=0;i<size;i+=4096)p[i]=3;return p[size-4096]!=3;}

// 独立符号、相邻调试文件与范围正负控：outside 只能出现在全程，不能计入局部。
#include <stdio.h>

static volatile unsigned long tick;
static volatile unsigned long noise;

__attribute__((noinline)) void outside(void) {
    for (int i = 0; i < 9000000; i++) noise += i;
}
__attribute__((noinline)) void count_work(void) {
    for (int i = 0; i < 90000000; i++) tick += i;
}
__attribute__((noinline)) void bench_summarize(void) {
    count_work();
    noise++;
}
int main(void) {
    outside();
    bench_summarize();
    outside();
    printf("%lu\n", tick);
    return 0;
}

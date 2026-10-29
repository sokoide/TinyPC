#include <sys/mman.h>
#include <stdlib.h>
__attribute__((noinline)) static void fail(int *p) {
    *p = 123;
}
int main(void) {
    void *p = mmap(NULL, 4096, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) return EXIT_FAILURE;
    fail(p);
    return 0;
}

#include <stdio.h>
int initialized = 7;
int zeroed;
static int twice(int x) { return x * 2; }
int main(void) {
    printf("hello ELF: %d %d\n", twice(initialized), zeroed);
    return 0;
}

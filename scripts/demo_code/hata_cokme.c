#include <stdlib.h>

int main(void)
{
    volatile int *pointer = NULL;
    *pointer = 1;
    return 0;
}

#include <stdlib.h>

/* C11, gerekli turler biliniyorsa kutuphane islevinin bildirimine izin verir. */
void *memset(void *destination, int value, size_t count);

int main(void)
{
    const size_t block_size = 100 * 1024 * 1024;
    /* Bellek yaziminin derleyici tarafindan silinmesini engeller. */
    void *(*volatile fill)(void *, int, size_t) = memset;

    for (;;) {
        void *block = malloc(block_size);
        if (block == NULL) {
            return 1;
        }

        fill(block, 1, block_size);
        /* Blok bilerek serbest birakilmaz. */
    }
}

#include <stdio.h>
#include <stdlib.h>

int main(void)
{
    int n;
    if (scanf("%d", &n) != 1 || n < 1) {
        return 1;
    }

    int *values = malloc((size_t)n * sizeof *values);
    if (values == NULL) {
        return 1;
    }

    for (int i = 0; i < n; i++) {
        if (scanf("%d", &values[i]) != 1) {
            free(values);
            return 1;
        }
    }

    long long current = values[0];
    long long best = values[0];
    for (int i = 1; i < n; i++) {
        if (current < 0) {
            current = values[i];
        } else {
            current += values[i];
        }
        if (current > best) {
            best = current;
        }
    }

    free(values);
    printf("%lld\n", best);
    return 0;
}

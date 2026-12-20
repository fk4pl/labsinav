#include <stdio.h>

int main(void)
{
    int n;
    int value;
    if (scanf("%d", &n) != 1 || n < 1) {
        return 1;
    }
    if (scanf("%d", &value) != 1) {
        return 1;
    }

    long long current = value;
    long long best = value;

    for (int i = 1; i < n; i++) {
        if (scanf("%d", &value) != 1) {
            return 1;
        }

        if (current < 0) {
            current = value;
        } else {
            current += value;
        }
        if (current > best) {
            best = current;
        }
    }

    printf("%lld\n", best);
    return 0;
}

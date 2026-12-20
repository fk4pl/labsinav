#include <stdio.h>

#define MOD 1000000007LL

int main(void)
{
    int n;
    if (scanf("%d", &n) != 1) {
        return 1;
    }

    long long previous = 0;
    long long current = 1;
    for (int i = 0; i < n; i++) {
        long long next = (previous + current) % MOD;
        previous = current;
        current = next;
    }

    printf("%lld\n", previous);
    return 0;
}

#include <stdio.h>

int main(void)
{
    long long n;
    if (scanf("%lld", &n) != 1) {
        return 1;
    }

    long long sum = 0;
    for (long long i = 1; i <= n; i++) {
        sum += i;
    }

    printf("%lld\n", sum);
    return 0;
}

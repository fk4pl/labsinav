#include <stdio.h>

#define MOD 1000000007LL

static long long fibonacci(int n)
{
    if (n < 2) {
        return n;
    }

    return (fibonacci(n - 1) + fibonacci(n - 2)) % MOD;
}

int main(void)
{
    int n;
    if (scanf("%d", &n) != 1) {
        return 1;
    }

    printf("%lld\n", fibonacci(n));
    return 0;
}

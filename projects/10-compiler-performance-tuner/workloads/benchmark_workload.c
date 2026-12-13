/* benchmark_workload.c — CPU-bound C workload for Project 10.
 *
 * A real, deterministic, compute-heavy workload:
 *   - Prime sieve (memory + branch behaviour)
 *   - Matrix multiply (cache + vectorisation sensitive)
 *   - Integer mixing loop (ILP / branch prediction sensitive)
 *
 * The program prints a checksum so the verifier can confirm that different
 * compiler configurations computed the *same* result.
 *
 * Usage: workload <iterations>
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <time.h>

static uint64_t sieve_primes(uint32_t limit) {
    uint8_t *composite = (uint8_t *)calloc(limit + 1, sizeof(uint8_t));
    if (!composite) return 0;
    uint64_t count = 0;
    for (uint32_t i = 2; i <= limit; i++) {
        if (!composite[i]) {
            count++;
            if ((uint64_t)i * i <= limit) {
                for (uint32_t j = i * i; j <= limit; j += i) composite[j] = 1;
            }
        }
    }
    free(composite);
    return count;
}

static double matrix_multiply(int n, int iters) {
    double *a = (double *)malloc(sizeof(double) * (size_t)n * n);
    double *b = (double *)malloc(sizeof(double) * (size_t)n * n);
    double *c = (double *)malloc(sizeof(double) * (size_t)n * n);
    if (!a || !b || !c) { free(a); free(b); free(c); return 0.0; }

    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++) {
            a[(size_t)i * n + j] = (double)((i * 7 + j * 3) % 13) * 0.25;
            b[(size_t)i * n + j] = (double)((i * 5 + j * 11) % 17) * 0.5;
        }

    for (int it = 0; it < iters; it++) {
        for (int i = 0; i < n; i++) {
            for (int j = 0; j < n; j++) {
                double sum = 0.0;
                for (int k = 0; k < n; k++) sum += a[(size_t)i * n + k] * b[(size_t)k * n + j];
                c[(size_t)i * n + j] = sum;
            }
        }
    }

    double checksum = 0.0;
    for (int i = 0; i < n * n; i++) checksum += c[i];

    free(a); free(b); free(c);
    return checksum;
}

static uint64_t integer_mix(uint64_t seed, int iters) {
    uint64_t x = seed;
    for (int i = 0; i < iters; i++) {
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        x = x * 0x9E3779B97F4A7C15ULL;
        if ((x & 0xFF) < 3) x += 0x5DEECE66DULL;
    }
    return x;
}

int main(int argc, char **argv) {
    int iterations = (argc > 1) ? atoi(argv[1]) : 3;

    clock_t t0 = clock();
    uint64_t primes = sieve_primes(200000);
    double msum = matrix_multiply(96, iterations);
    uint64_t mixed = integer_mix(0x123456789ABCDEFULL, 2000000 * iterations);
    clock_t t1 = clock();

    double elapsed = (double)(t1 - t0) / CLOCKS_PER_SEC;

    /* Checksum combines every result so the verifier can compare runs. */
    uint64_t checksum = primes;
    checksum = checksum * 31u + (uint64_t)(msum * 1000.0);
    checksum = checksum * 31u + mixed;

    printf("elapsed_seconds=%.6f\n", elapsed);
    printf("primes=%llu\n", (unsigned long long)primes);
    printf("matrix_checksum=%.6f\n", msum);
    printf("mix=%llu\n", (unsigned long long)mixed);
    printf("checksum=%llu\n", (unsigned long long)checksum);
    return 0;
}

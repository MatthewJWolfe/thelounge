// One fresh hardware seed per draw. Never use the output if RDSEED reports busy.
#include <immintrin.h>
#include <cpuid.h>

int lounge_seed(unsigned long long *out) {
    unsigned int a, b, c, d;
    if (!__get_cpuid_count(7, 0, &a, &b, &c, &d) || !(b & bit_RDSEED))
        return 0;
    for (int retry = 0; retry < 128; ++retry) {
        if (_rdseed64_step(out)) return 1;
        _mm_pause();
    }
    return 0;
}

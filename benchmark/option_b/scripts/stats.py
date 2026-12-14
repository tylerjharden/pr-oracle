
from math import comb
def binom_cdf(k, n, p): return sum(comb(n, i) * p**i * (1-p)**(n-i) for i in range(0, k+1))
def _bisect(f):
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo+hi)/2
        if f(mid): lo = mid
        else: hi = mid
    return (lo+hi)/2
def clopper_pearson(k, n, alpha=0.05):
    lower = 0.0 if k == 0 else _bisect(lambda p: 1-binom_cdf(k-1, n, p) < alpha/2)
    upper = 1.0 if k == n else _bisect(lambda p: binom_cdf(k, n, p) > alpha/2)
    return lower, upper
def mcnemar_exact(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * binom_cdf(min(b, c), n, 0.5))

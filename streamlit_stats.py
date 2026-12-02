"""Educational KM / Greenwood simulation; clinical estimates remain R-generated."""
import math
from statistics import NormalDist

import numpy as np
import pandas as pd

Z = NormalDist().inv_cdf(0.975)


def km_point(time, status, t0):
    time, status = np.asarray(time, dtype=float), np.asarray(status)
    if (time.size == 0 or time.shape != status.shape or time.ndim != 1
            or not np.isfinite(time).all() or (time < 0).any()
            or not np.isin(status, [0, 1]).all() or not np.isfinite(t0) or t0 < 0):
        raise ValueError("Invalid follow-up, event status or evaluation time")
    result = dict(survival=math.nan, risk=int((time >= t0).sum()), supported=bool(t0 <= time.max()),
                  normal_lower=math.nan, normal_upper=math.nan,
                  loglog_lower=math.nan, loglog_upper=math.nan)
    if not result["supported"]:
        return result
    s, greenwood = 1.0, 0.0
    for t in np.unique(time[(status == 1) & (time <= t0)]):
        n = int((time >= t).sum())
        deaths = int(((time == t) & (status == 1)).sum())
        s *= 1 - deaths / n
        greenwood = greenwood + deaths / (n * (n-deaths)) if n > deaths else math.nan
    result["survival"] = s
    variance = s*s*greenwood
    if math.isfinite(variance):
        se = math.sqrt(variance)
        result.update(normal_lower=s-Z*se, normal_upper=s+Z*se)
        if 0 < s < 1:
            se_g = se / (s*abs(math.log(s)))
            # Stable inverse complementary-log-log; extreme bounds approach 0 or 1.
            def inverse(x):
                return 0.0 if x > 700 else math.exp(-math.exp(x))
            center = math.log(-math.log(s))
            result.update(loglog_lower=inverse(center+Z*se_g), loglog_upper=inverse(center-Z*se_g))
    return result


def simulate(n=100, event_rate=0.1, censor_rate=0.05, t0=5.0, replicates=200, seed=20261101):
    if not (25 <= n <= 500 and 50 <= replicates <= 500 and n == int(n)
            and replicates == int(replicates) and 0.01 <= event_rate <= 1
            and 0.005 <= censor_rate <= 1 and 0 <= t0 <= 30):
        raise ValueError("Simulation parameters outside the supported bounds")
    rng = np.random.default_rng(seed)
    truth = math.exp(-event_rate*t0)
    draws = []
    for _ in range(replicates):
        event = rng.exponential(1/event_rate, n)
        censor = rng.exponential(1/censor_rate, n)
        p = km_point(np.minimum(event, censor), (event <= censor).astype(int), t0)
        p["censoring"] = float((event > censor).mean())
        draws.append(p)
    df = pd.DataFrame(draws)
    rows = []
    for method in ["normal", "loglog"]:
        lo, hi = df[f"{method}_lower"], df[f"{method}_upper"]
        valid = np.isfinite(lo) & np.isfinite(hi)
        hit = valid & (lo <= truth) & (hi >= truth)
        coverage = float(hit[valid].mean()) if valid.any() else math.nan
        all_rate = float(hit.mean())
        rows.append(dict(method=method, true_survival=truth, defined=int(valid.sum()),
                         undefined=int((~valid).sum()), unsupported=int((~df.supported).sum()),
                         coverage_defined=coverage,
                         mcse_defined=math.sqrt(coverage*(1-coverage)/valid.sum()) if valid.any() else math.nan,
                         success_all=all_rate, mean_width=float((hi-lo)[valid].mean()) if valid.any() else math.nan,
                         boundary_violations=int((valid & ((lo < 0) | (hi > 1))).sum()),
                         mean_censoring=float(df.censoring.mean()), theoretical_censoring=censor_rate/(event_rate+censor_rate)))
    return pd.DataFrame(rows)

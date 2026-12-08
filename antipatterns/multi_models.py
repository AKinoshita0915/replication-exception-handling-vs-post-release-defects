#!/usr/bin/env python3
"""Final report (E4, E7): Dummy Handler versus post-release defects across 12 releases.

Usage: multi_models.py OUT_DIR       (reads OUT_DIR/multi_files.csv written by multi_release.py)
Writes OUT_DIR/multi_models.txt

Unit: one catch file in one release ("file-release"). The same file can appear in up to three releases of
a library, so all uncertainty is computed with files (library + path) as clusters: cluster-robust
standard errors and a cluster bootstrap (resampling files together with all their releases).

Pre-registered final test (E7): Firth logistic regression  defective ~ dummy + log10(LOC) + library.
Supported if the 95% cluster-bootstrap interval of the Dummy Handler odds ratio is above 1 AND the
optimism-corrected Nagelkerke R2 gain of BSAP over BASE is above 0 (BASE = log10(LOC) + library).
Process metrics are not used for the extra releases (in the first four releases churn and authors added
nothing, Wald p 0.93 and 0.94).
"""
import sys
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import fisher_exact, norm
from statsmodels.stats.contingency_tables import StratifiedTable

warnings.filterwarnings("ignore")
RNG = np.random.default_rng(5570)
NBOOT = 2000


def design(df, dummy_col="dummy"):
    X = pd.get_dummies(df["library"], drop_first=True).astype(float)
    X.insert(0, "logloc", np.log10(df["loc"].astype(float)))
    if dummy_col:
        X.insert(0, "dummy", df[dummy_col].astype(float))
    X.insert(0, "const", 1.0)
    return X


def fit_ridge(X, y, ridge=1e-6, it=60):
    """Logistic regression by Newton steps with a tiny ridge so that resamples never fail."""
    b = np.zeros(X.shape[1]); I = np.eye(X.shape[1]) * ridge; I[0, 0] = 0
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b)); W = p * (1 - p)
        step = np.linalg.solve(X.T @ (X * W[:, None]) + I, X.T @ (y - p) - I @ b)
        b += step
        if np.abs(step).max() < 1e-9:
            break
    return b


def loglik(X, y, b):
    z = X @ b
    return float(np.sum(y * z - np.logaddexp(0, z)))


def nagelkerke(X, y, b):
    n = len(y); p0 = y.mean()
    ll0 = n * (p0 * np.log(p0) + (1 - p0) * np.log(1 - p0))
    ll = loglik(X, y, b)
    cs = 1 - np.exp(2 * (ll0 - ll) / n)
    return cs / (1 - np.exp(2 * ll0 / n))


def firth(X, y, it=100):
    """Firth (1993) bias-reduced logistic regression."""
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b)); W = p * (1 - p)
        XtWX = X.T @ (X * W[:, None]); inv = np.linalg.inv(XtWX)
        h = np.einsum("ij,jk,ik->i", X, inv, X) * W
        step = inv @ (X.T @ (y - p + h * (0.5 - p)))
        b += step
        if np.abs(step).max() < 1e-9:
            break
    return b


def main(out):
    f = pd.read_csv(f"{out}/multi_files.csv")
    f = f[f.catch_blocks > 0].copy()
    f["dummy"] = (f.dummy_handler > 0).astype(int)
    f["dummy_empty_f"] = (f.dummy_empty > 0).astype(int)
    f["dummy_or_swallow"] = ((f.dummy_handler > 0) | (f.swallow_like > 0)).astype(int)
    f["cluster"] = f.library + ":" + f.file
    L = []; say = L.append

    def tab(g, c="dummy"):
        return np.array([[((g[c] == 1) & (g.defective == 1)).sum(), ((g[c] == 0) & (g.defective == 1)).sum()],
                         [((g[c] == 1) & (g.defective == 0)).sum(), ((g[c] == 0) & (g.defective == 0)).sum()]])

    say(f"file-releases: {len(f)}  unique files: {f.cluster.nunique()}  defective file-releases: {f.defective.sum()}  "
        f"unique defective files: {f[f.defective == 1].cluster.nunique()}")
    say("\nper release: files, defective, files with a Dummy Handler, defective with a Dummy Handler")
    for name, g in f.groupby("release", sort=False):
        t = tab(g)
        say(f"  {name:12s} files {len(g):3d}  defective {g.defective.sum():2d}  dummy {g.dummy.sum():2d}  defective&dummy {t[0,0]}")
    t = tab(f)
    say(f"\npooled 2x2 [[def&dummy, def&no], [other&dummy, other&no]] = {t.tolist()}")
    o, p = fisher_exact(t)
    say(f"pooled Fisher (files treated as independent, so p is optimistic): OR {o:.2f}, p {p:.4f}")
    shares = (t[0, 0] / t[0].sum(), t[1, 0] / t[1].sum())
    say(f"Dummy Handler in {100*shares[0]:.1f}% of defective and {100*shares[1]:.1f}% of other file-releases")
    say(f"median LOC: defective {f[f.defective==1]['loc'].median():.0f}, other {f[f.defective==0]['loc'].median():.0f}")

    def primary(df, col="dummy"):
        X = design(df.assign(dummy=df[col])); y = df.defective.values.astype(float)
        m = sm.Logit(y, X).fit(disp=0, cov_type="cluster", cov_kwds={"groups": pd.factorize(df.cluster)[0]})
        b, se = m.params["dummy"], m.bse["dummy"]
        return np.exp(b), np.exp(b - 1.96 * se), np.exp(b + 1.96 * se), m.pvalues["dummy"]

    def line(name, df, col="dummy"):
        try:
            orr, lo, hi, pv = primary(df, col)
            say(f"  {name:38s} OR {orr:5.2f}  95% CI {lo:5.2f}-{hi:6.2f}  p {pv:.3f}   (n={len(df)}, defective={df.defective.sum()})")
        except Exception as e:
            say(f"  {name:38s} could not be fitted ({type(e).__name__})")

    say("\n== Logistic regression: defective ~ Dummy Handler + log10(LOC) + library, file-clustered standard errors ==")
    line("all 12 releases", f)
    line("first four releases only (as in A4)", f[f.release.isin(["lang314", "codec116", "compress125", "gson211"])])
    line("extra eight releases only", f[~f.release.isin(["lang314", "codec116", "compress125", "gson211"])])
    for lib in ["Lang", "Codec", "Compress", "Gson"]:
        line(f"without {lib}", f[f.library != lib])
    say("\n== Alternative definitions of the flag (E3) ==")
    line("empty handlers only", f, "dummy_empty_f")
    line("Dummy Handler + return-only/continue/break", f, "dummy_or_swallow")
    g = f.copy(); g["defective"] = g.defective_no_window_end
    line("fixes after window also count", g)

    say("\n== Mantel-Haenszel by release (12 strata) and by library ==")
    for key in ["release", "library"]:
        tabs = [tab(g) for _, g in f.groupby(key) if tab(g).min(axis=1).max() > 0 and (tab(g)[0].sum() > 0)]
        tabs = [x for x in tabs if (x.sum(axis=0) > 0).all() and (x.sum(axis=1) > 0).all()]
        st = StratifiedTable(tabs); lo, hi = st.oddsratio_pooled_confint()
        say(f"  by {key:8s} ({len(tabs)} usable strata): OR {st.oddsratio_pooled:.2f}  95% CI {lo:.2f}-{hi:.2f}  p {st.test_null_odds().pvalue:.4f}  (files treated as independent)")
    ors = []
    for name, g in f.groupby("release", sort=False):
        t = tab(g)
        if t[0].sum() > 0:
            ors.append((name, (t[0, 0] + .5) * (t[1, 1] + .5) / ((t[0, 1] + .5) * (t[1, 0] + .5))))
    say("  per-release OR (0.5 added to cells): " + ", ".join(f"{n} {v:.1f}" for n, v in ors))
    say(f"  releases with OR above 1: {sum(v > 1 for _, v in ors)} of {len(ors)} that have defective files")

    # ---- cluster bootstrap: Firth OR and optimism-corrected R2 gain -----------------------------------
    X1 = design(f).values; X0 = design(f, None).values; y = f.defective.values.astype(float)
    idx_by = f.groupby("cluster").indices; keys = list(idx_by)
    b_full = firth(X1, y); or_firth = float(np.exp(b_full[1]))
    r2_base_app = nagelkerke(X0, y, fit_ridge(X0, y)); r2_bsap_app = nagelkerke(X1, y, fit_ridge(X1, y))
    ors_b, opt0, opt1, gain_app = [], [], [], []
    for _ in range(NBOOT):
        pick = RNG.choice(len(keys), len(keys))
        rows = np.concatenate([idx_by[keys[k]] for k in pick])
        yb = y[rows]
        if yb.sum() < 3:
            continue
        try:
            ors_b.append(float(np.exp(firth(X1[rows], yb)[1])))
            b0 = fit_ridge(X0[rows], yb); b1 = fit_ridge(X1[rows], yb)
            gain_app.append(nagelkerke(X1[rows], yb, b1) - nagelkerke(X0[rows], yb, b0))
            opt0.append(nagelkerke(X0[rows], yb, b0) - nagelkerke(X0, y, b0))
            opt1.append(nagelkerke(X1[rows], yb, b1) - nagelkerke(X1, y, b1))
        except np.linalg.LinAlgError:
            continue
    lo, hi = np.percentile(ors_b, [2.5, 97.5])
    c0 = r2_base_app - np.mean(opt0); c1 = r2_bsap_app - np.mean(opt1)
    say(f"\n== Final test (E7): Firth logistic, file-cluster bootstrap with {len(ors_b)} usable resamples ==")
    say(f"Dummy Handler odds ratio (Firth): {or_firth:.2f}, 95% bootstrap interval {lo:.2f} to {hi:.2f}; "
        f"share of resamples with OR > 1: {np.mean(np.array(ors_b) > 1):.3f}")
    say(f"Nagelkerke R2, apparent: BASE {r2_base_app:.3f}, BSAP {r2_bsap_app:.3f}")
    say(f"Nagelkerke R2, optimism-corrected: BASE {c0:.3f}, BSAP {c1:.3f}; gain of BSAP over BASE = {c1 - c0:+.3f}")
    gl, gh = np.percentile(gain_app, [2.5, 97.5])
    say(f"  apparent gain in the resamples: median {np.median(gain_app):+.3f}, 95% range {gl:+.3f} to {gh:+.3f}; "
        f"share of resamples with a positive gain: {np.mean(np.array(gain_app) > 0):.3f}")
    verdict = (lo > 1) and (c1 - c0 > 0)
    say(f"Decision rule (interval above 1 and gain above 0): {'SUPPORTED' if verdict else 'NOT SUPPORTED'}")

    # ---- power -----------------------------------------------------------------------------------------
    from statsmodels.stats.power import NormalIndPower
    from statsmodels.stats.proportion import proportion_effectsize
    nd, no = (y == 1).sum(), (y == 0).sum()
    es = proportion_effectsize(shares[0], shares[1])
    pw = NormalIndPower().power(es, nobs1=nd, ratio=no / nd, alpha=0.05)
    say(f"\npower of a two-proportion test at the observed shares, {int(nd)} vs {int(no)} file-releases "
        f"(ignores clustering, so optimistic): {pw:.2f}")
    text = "\n".join(L)
    open(f"{out}/multi_models.txt", "w").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main(sys.argv[1])

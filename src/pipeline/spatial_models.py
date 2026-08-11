# -*- coding: utf-8 -*-
"""空間計量:把空間相依從「修正標準誤」推進到「進入模型」。

`spatial_diagnostics.py` 已證實村里殘差有強烈空間相依,並改用鄉鎮層
cluster-robust 標準誤。但 cluster-robust 只修**推論**、不修**模型**:點估計
原封不動,等於仍然假設「鄰居的 y 不影響我」。若真實資料生成過程含空間外溢,
OLS 的 β 會把鄰居的效果記到自己頭上,β 本身就有偏。

本腳本配適兩個標準空間模型並比較點估計是否移動:

  SAR(spatial lag)   y = ρWy + Xβ + ε          鄰里的**結果**外溢
  SEM(spatial error) y = Xβ + u, u = λWu + ε   只是**遺漏變數**有空間結構

兩者政策意涵不同:SAR 下 X 的平均總效果是 β/(1−ρ)(含空間回饋),SEM 下仍是
β。故先用 OLS 的 LM 檢定挑模型,再兩個都報,讓讀者看見結論對設定的敏感度。

估計法用 GMM(GM_Lag 的空間 2SLS、GM_Error_Het 的異質穩健 GMM)而非 ML:
應變數是 log1p(每萬人店數),零值占比高、明顯非常態,ML 的常態假設不成立;
且 n≈7,700 時 ML 的行列式運算沒有必要的成本。

**空間分塊交叉驗證**:隨機 K-fold 在空間資料上樂觀偏誤——測試村里的鄰居就在
訓練集裡,等於偷看答案。故同時報隨機 10-fold、鄉鎮分組、留一縣市三種切法的
樣本外 R²,差距即「隨機 CV 高估了多少」。

輸出 data/processed/spatial_models.csv 與 spatial_cv.csv。
"""
from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
from libpysal.weights import WSP
from scipy import stats
from sklearn.model_selection import GroupKFold, KFold
from spreg import OLS, GM_Error_Het, GM_Lag

from accessibility import load_villages
from config import PROCESSED
from spatial_diagnostics import K_MAIN, knn_weights

SEED = 20260811
N_SPLITS = 10

# (欄位, 標籤) —— 三個效標都是「每萬人店數」,取 log1p 後配適線性模型
SPECS = [
    ("n_closed", "歷來已歇業超商(closure)"),
    ("n_cvs_now", "現況四大超商"),
    ("n_shopee_now", "現況蝦皮店到店"),
]

# 兩種設定。基準式對應原 NB-GLM 的 `log(人口)` offset(係數固定為 1),
# 故右式只留 demand_z;加控制式把 log 人口放成自由項,檢查 β 是否靠人口撐著。
# 兩者要分開報:demand_z 與 log_pop_z 的相關達 0.84(VIF≈3.3),放進同一式
# 會稀釋 β_demand,直接拿去和 offset 版的 NB 係數比並不對等。
FORMS = {"基準(人口為 offset)": ["demand_z"],
         "加控制(自由 log 人口)": ["demand_z", "log_pop_z"]}


def panel() -> pd.DataFrame:
    """白地成因面板 ∩ 分析區內且納入需求,接上代表點座標。"""
    w = pd.read_csv(PROCESSED / "whitespace_closure.csv", dtype={"VILLCODE": str})
    acc = pd.read_csv(PROCESSED / "accessibility.csv", dtype={"VILLCODE": str})
    pts = load_villages()[["VILLCODE", "lon", "lat"]]
    d = (w.merge(acc[["VILLCODE", "in_analysis_area", "include_in_demand"]],
                 on="VILLCODE", how="left")
          .merge(pts, on="VILLCODE", how="left"))
    d = d[d["in_analysis_area"].fillna(False) & d["include_in_demand"].fillna(False)
          & (d["population"] > 0) & d["lon"].notna()].reset_index(drop=True)

    d["demand_z"] = _z(d["demand_score"])
    d["log_pop_z"] = _z(np.log(d["population"]))
    for col, _ in SPECS:
        d[f"y_{col}"] = np.log1p(d[col].fillna(0.0) / d["population"] * 1e4)
    d["TOWNCODE"] = d["VILLCODE"].str[:8]
    return d


def _z(s) -> np.ndarray:
    a = np.asarray(s, dtype=float)
    return (a - a.mean()) / a.std()


def total_impact(lag, j: int) -> tuple[float, float, float]:
    """SAR 第 j 個係數的平均總效果 T = β/(1−ρ),SE 用 delta method。

    ∂T/∂β = 1/(1−ρ),∂T/∂ρ = β/(1−ρ)²;變異數取自 GM_Lag 的聯合 VC 矩陣,
    故 β 與 ρ 的共變數有被算進去。直接對 β 做 z 檢定會低估總效果的顯著性,
    因為 SAR 把一部分效果搬到了空間回饋項上。
    """
    b = float(lag.betas[j, 0])
    rho = float(lag.betas[-1, 0])
    g = np.array([1.0 / (1 - rho), b / (1 - rho) ** 2])
    idx = [j, lag.betas.shape[0] - 1]
    V = np.asarray(lag.vm)[np.ix_(idx, idx)]
    se = float(np.sqrt(g @ V @ g))
    t = b / (1 - rho)
    return t, se, float(2 * stats.norm.sf(abs(t / se)))


def fit_all(d: pd.DataFrame, w) -> pd.DataFrame:
    rows = []
    for form, xnames in FORMS.items():
        X = d[xnames].to_numpy(float)
        for col, label in SPECS:
            rows += _fit_one(d, w, form, xnames, X, col, label)
    return pd.DataFrame(rows)


def _fit_one(d, w, form, xnames, X, col, label) -> list[dict]:
    y = d[f"y_{col}"].to_numpy(float).reshape(-1, 1)
    with contextlib.redirect_stdout(io.StringIO()):   # spreg 會印模型名
        ols = OLS(y, X, w=w, spat_diag=True, moran=True, robust="white",
                  name_y=col, name_x=xnames)
        lag = GM_Lag(y, X, w=w, w_lags=2, robust="white",
                     name_y=col, name_x=xnames)
        err = GM_Error_Het(y, X, w=w, name_y=col, name_x=xnames)

    rho = float(lag.betas[-1, 0])
    lam = float(err.betas[-1, 0])
    rows = []
    for j, xn in enumerate(xnames, start=1):
        b_ols = float(ols.betas[j, 0])
        b_lag = float(lag.betas[j, 0])
        b_err = float(err.betas[j, 0])
        tot, tot_se, tot_p = total_impact(lag, j)
        rows.append({
            "form": form, "spec": col, "label": label, "n": len(d), "x": xn,
            "beta_ols": b_ols, "se_ols": float(ols.std_err[j]),
            "p_ols": float(ols.t_stat[j][1]),
            "beta_sar": b_lag, "se_sar": float(lag.std_err[j]),
            "p_sar": float(lag.z_stat[j][1]),
            "sar_total": tot, "sar_total_se": tot_se, "sar_total_p": tot_p,
            "beta_sem": b_err, "se_sem": float(err.std_err[j]),
            "p_sem": float(err.z_stat[j][1]),
            "rho": rho, "lambda": lam,
            "shrink_sar": b_lag / b_ols if b_ols else np.nan,
            "shrink_sem": b_err / b_ols if b_ols else np.nan,
            "moran_resid_I": float(ols.moran_res[0]),
            "moran_resid_p": float(ols.moran_res[2]),
            "rlm_lag_p": float(ols.rlm_lag[1]),
            "rlm_error_p": float(ols.rlm_error[1]),
            "r2_ols": float(ols.r2),
        })
    return rows


def _oos_r2(d: pd.DataFrame, ycol: str, xnames, splits) -> float:
    """樣本外 R²(以訓練集均值為基準,故可能為負)。"""
    X = np.column_stack([np.ones(len(d)), d[xnames].to_numpy(float)])
    y = d[ycol].to_numpy(float)
    sse = sst = 0.0
    for tr, te in splits:
        b, *_ = np.linalg.lstsq(X[tr], y[tr], rcond=None)
        sse += float(((y[te] - X[te] @ b) ** 2).sum())
        sst += float(((y[te] - y[tr].mean()) ** 2).sum())
    return 1 - sse / sst


def cross_validate(d: pd.DataFrame) -> pd.DataFrame:
    town = d["TOWNCODE"].to_numpy()
    county = d["VILLCODE"].str[:5].to_numpy()
    schemes = {
        "隨機 10-fold": list(KFold(N_SPLITS, shuffle=True,
                                   random_state=SEED).split(d)),
        "鄉鎮分組 10-fold": list(GroupKFold(N_SPLITS).split(d, groups=town)),
        "留一縣市": [(np.flatnonzero(county != c), np.flatnonzero(county == c))
                     for c in np.unique(county)],
    }
    rows = []
    for form, xnames in FORMS.items():
        for col, label in SPECS:
            base = None
            for name, sp in schemes.items():
                r2 = _oos_r2(d, f"y_{col}", xnames, sp)
                base = r2 if base is None else base
                rows.append({"form": form, "spec": col, "label": label,
                             "scheme": name, "n_fold": len(sp), "oos_r2": r2,
                             "vs_random": r2 - base})
    return pd.DataFrame(rows)


def main() -> None:
    d = panel()
    print(f"面板 {len(d):,} 村里(分析區內 ∧ 納入需求 ∧ 人口>0)")
    S = knn_weights(d["lon"].to_numpy(), d["lat"].to_numpy(), K_MAIN)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        w = WSP(S.tocsr()).to_W(silence_warnings=True)
        w.transform = "r"
        m = fit_all(d, w)
    print(f"空間權重:KNN k={K_MAIN}、row-standardized(與 spatial_diagnostics 同)")
    print(f"corr(demand_z, log_pop_z) = "
          f"{np.corrcoef(d['demand_z'], d['log_pop_z'])[0, 1]:.3f}"
          f"(VIF≈{1 / (1 - np.corrcoef(d['demand_z'], d['log_pop_z'])[0, 1] ** 2):.2f})")

    for form in FORMS:
        mf = m[m["form"] == form]
        print(f"\n{'=' * 8} {form} {'=' * 8}")
        print("OLS 殘差空間相依與模型選擇(LM 穩健版):")
        for col, label in SPECS:
            r = mf[mf["spec"] == col].iloc[0]
            pref = "lag" if r["rlm_lag_p"] < r["rlm_error_p"] else "error"
            print(f"  {label}:R² {r['r2_ols']:.3f}、殘差 Moran I "
                  f"{r['moran_resid_I']:+.3f} (p={r['moran_resid_p']:.3g});"
                  f"RLM-lag p={r['rlm_lag_p']:.3g}、"
                  f"RLM-error p={r['rlm_error_p']:.3g} → 偏好 {pref}")

        print("\nβ_demand 點估計(每 1 SD 需求分數,應變數為 log1p 每萬人店數):")
        for col, label in SPECS:
            r = mf[(mf["spec"] == col) & (mf["x"] == "demand_z")].iloc[0]
            print(f"  {label}(ρ={r['rho']:+.3f}、λ={r['lambda']:+.3f}):")
            print(f"      OLS      {r['beta_ols']:+.4f} (p={r['p_ols']:.3g})")
            print(f"      SAR 直接 {r['beta_sar']:+.4f} (p={r['p_sar']:.3g})"
                  f"  ×{r['shrink_sar']:.2f} of OLS")
            print(f"      SAR 總效 {r['sar_total']:+.4f} (p={r['sar_total_p']:.3g}"
                  f",delta SE={r['sar_total_se']:.4f})")
            print(f"      SEM      {r['beta_sem']:+.4f} (p={r['p_sem']:.3g})"
                  f"  ×{r['shrink_sem']:.2f} of OLS")

    cv = cross_validate(d)
    print("\n=== 空間分塊交叉驗證(樣本外 R²,OLS 設定)===")
    for form in FORMS:
        print(f"  [{form}]")
        for col, label in SPECS:
            s = (cv[(cv["form"] == form) & (cv["spec"] == col)]
                 .set_index("scheme")["oos_r2"])
            print(f"    {label}:隨機 {s['隨機 10-fold']:.3f}、"
                  f"鄉鎮分組 {s['鄉鎮分組 10-fold']:.3f}、"
                  f"留一縣市 {s['留一縣市']:.3f}(最大掉幅 "
                  f"{s.min() - s['隨機 10-fold']:+.3f})")

    m.to_csv(PROCESSED / "spatial_models.csv", index=False, encoding="utf-8-sig")
    cv.to_csv(PROCESSED / "spatial_cv.csv", index=False, encoding="utf-8-sig")
    print(f"\n[written] {PROCESSED / 'spatial_models.csv'}")
    print(f"[written] {PROCESSED / 'spatial_cv.csv'}")


if __name__ == "__main__":
    main()

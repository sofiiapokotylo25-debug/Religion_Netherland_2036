#!/usr/bin/env python3
"""Cohort-by-wave descriptives and a transparent exploratory forecast."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PLACEHOLDER = "REPLACE_WITH"


def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    serialized = json.dumps(cfg)
    if PLACEHOLDER in serialized or any(year == 0 for year in cfg["wave_years"].values()):
        raise ValueError("Config has placeholders. Verify all columns, codes, and wave years against the codebook.")
    if len(cfg["wave_years"]) < 3:
        raise ValueError("The assignment requires at least three survey waves.")
    return cfg


def read_data(cfg):
    df = pd.read_csv(cfg["data_file"], dtype=str, low_memory=False)
    needed = {cfg["country_column"], cfg["wave_column"], cfg["birth_year_column"]}
    if cfg.get("weight_column"):
        needed.add(cfg["weight_column"])
    needed.update(spec["column"] for spec in cfg["dimensions"].values())
    missing = needed.difference(df.columns)
    if missing:
        raise ValueError(f"Configured columns absent from CSV: {sorted(missing)}")

    df = df[df[cfg["country_column"]].str.strip() == str(cfg["country_value"]).strip()].copy()
    wave_lookup = {str(k).strip(): int(v) for k, v in cfg["wave_years"].items()}
    df["survey_year"] = df[cfg["wave_column"]].str.strip().map(wave_lookup)
    df = df.dropna(subset=["survey_year"])
    df["survey_year"] = df["survey_year"].astype(int)
    df["birth_year"] = pd.to_numeric(df[cfg["birth_year_column"]], errors="coerce")
    df = df.dropna(subset=["birth_year"])
    df["birth_year"] = df["birth_year"].astype(int)
    width = int(cfg["cohort_width"])
    if width < 1:
        raise ValueError("cohort_width must be positive")
    df["cohort_start"] = (df["birth_year"] // width) * width
    df["cohort"] = df["cohort_start"].map(lambda y: f"{y}–{y + width - 1}")
    df["_weight"] = 1.0
    if cfg.get("weight_column"):
        df["_weight"] = pd.to_numeric(df[cfg["weight_column"]], errors="coerce")
        df.loc[df["_weight"] <= 0, "_weight"] = np.nan

    missing_values = {str(v).strip() for v in cfg.get("missing_values", [])}
    for name, spec in cfg["dimensions"].items():
        yes = {str(v).strip() for v in spec["yes_values"]}
        raw = df[spec["column"]].str.strip()
        valid = raw.notna() & ~raw.isin(missing_values)
        df[name] = np.where(valid, raw.isin(yes).astype(float), np.nan)
    return df


def summarize(df, cfg):
    rows = []
    for (year, start, cohort), group in df.groupby(["survey_year", "cohort_start", "cohort"], sort=True):
        for measure in cfg["dimensions"]:
            valid = group[measure].notna() & group["_weight"].notna()
            sub = group.loc[valid]
            denom = sub["_weight"].sum()
            rows.append({"survey_year": int(year), "cohort_start": int(start), "cohort": cohort,
                         "dimension": measure, "proportion": (sub[measure] * sub["_weight"]).sum() / denom if denom else np.nan,
                         "n": int(len(sub)), "weighted_denominator": float(denom)})
    return pd.DataFrame(rows)


def forecast_once(df, cfg, rng):
    """Resample within wave (if rng supplied), fit cohort trends, aggregate latest-wave mix."""
    if rng is not None:
        samples = []
        for _, wave in df.groupby("survey_year", sort=False):
            idx = rng.integers(0, len(wave), size=len(wave))
            samples.append(wave.iloc[idx].copy())
        df = pd.concat(samples, ignore_index=True)
    stats = summarize(df, cfg)
    latest = int(df["survey_year"].max())
    target = int(cfg["forecast_year"])
    output = {}
    for measure in cfg["dimensions"]:
        m = stats[(stats.dimension == measure) & stats.proportion.notna()]
        last = m[m.survey_year == latest].copy()
        if last.empty:
            output[measure] = np.nan
            continue
        total = last.weighted_denominator.sum()
        cohort_weights = dict(zip(last.cohort_start, last.weighted_denominator / total))
        estimates = []
        weights = []
        for cohort_start, weight in cohort_weights.items():
            points = m[m.cohort_start == cohort_start].sort_values("survey_year")
            if points.survey_year.nunique() < 2:
                continue
            x = points.survey_year.to_numpy(dtype=float)
            y = points.proportion.to_numpy(dtype=float)
            prediction = np.polyval(np.polyfit(x, y, 1), target)
            estimates.append(float(np.clip(prediction, 0, 1)))
            weights.append(float(weight))
        output[measure] = float(np.average(estimates, weights=weights)) if weights else np.nan
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.json")
    args = parser.parse_args()
    cfg = load_config(args.config)
    df = read_data(cfg)
    waves = sorted(df.survey_year.unique().tolist())
    if len(waves) < 3:
        raise ValueError(f"Only {len(waves)} configured waves have data for this country; at least three are required.")
    out = Path("results")
    out.mkdir(exist_ok=True)

    stats = summarize(df, cfg)
    stats.to_csv(out / "cohort_by_wave.csv", index=False)
    rng = np.random.default_rng(int(cfg["random_seed"]))
    reps = int(cfg["bootstrap_repetitions"])
    draws = [forecast_once(df, cfg, rng) for _ in range(reps)]
    forecast_year = int(cfg["forecast_year"])
    rows = []
    for measure in cfg["dimensions"]:
        vals = np.array([d[measure] for d in draws], dtype=float)
        vals = vals[np.isfinite(vals)]
        point = forecast_once(df, cfg, None)[measure]
        rows.append({"dimension": measure, "year": forecast_year, "estimate": point,
                     "lower_95": float(np.quantile(vals, .025)) if len(vals) else np.nan,
                     "upper_95": float(np.quantile(vals, .975)) if len(vals) else np.nan,
                     "bootstrap_successful_repetitions": int(len(vals))})
    forecast = pd.DataFrame(rows)
    forecast.to_csv(out / "forecast_2036.csv", index=False)

    for measure in cfg["dimensions"]:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        subset = stats[(stats.dimension == measure) & stats.proportion.notna()]
        for cohort, group in subset.groupby("cohort", sort=True):
            group = group.sort_values("survey_year")
            ax.plot(group.survey_year, group.proportion, marker="o", label=cohort)
        ax.set(title=f"{measure.title()} by birth cohort and wave", xlabel="Survey year", ylabel="Proportion")
        ax.set_ylim(0, 1)
        ax.legend(title="Birth cohort", bbox_to_anchor=(1.02, 1), loc="upper left", fontsize="small")
        fig.tight_layout()
        fig.savefig(out / f"{measure}_by_cohort.png", dpi=160)
        plt.close(fig)

    # Honest back-cast: leave the latest wave out of trend fitting, forecast it,
    # and compare with its observed cohort-mix estimate.
    backcast_year = int(cfg.get("backcast_year", 0))
    if backcast_year not in waves:
        backcast_year = waves[-1]
    train = df[df.survey_year < backcast_year]
    if train.survey_year.nunique() >= 2:
        back_cfg = dict(cfg)
        back_cfg["forecast_year"] = backcast_year
        predicted = forecast_once(train, back_cfg, None)
        held = summarize(df[df.survey_year == backcast_year], cfg)
        back_rows = []
        for measure in cfg["dimensions"]:
            m = held[(held.dimension == measure) & held.proportion.notna()]
            denom = m.weighted_denominator.sum()
            observed = float((m.proportion * m.weighted_denominator).sum() / denom) if denom else np.nan
            estimate = predicted[measure]
            back_rows.append({"dimension": measure, "held_out_year": backcast_year,
                              "predicted": estimate, "observed": observed,
                              "absolute_error": abs(estimate - observed) if np.isfinite(estimate) and np.isfinite(observed) else np.nan})
        pd.DataFrame(back_rows).to_csv(out / "backcast.csv", index=False)
    print(f"Wrote summaries and forecast to {out.resolve()}; inspect recodes, denominators, and limitations before interpretation.")


if __name__ == "__main__":
    main()

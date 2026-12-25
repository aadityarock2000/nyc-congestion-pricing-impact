"""MLflow tracking: one parent run per analysis, one nested run per outcome."""

from __future__ import annotations

import math
import os
import subprocess

import pandas as pd

from .paths import CONFIG, RESULTS, ROOT
from .study import OutcomeResult

EXPERIMENT = "congestion-pricing-impact"


def _commit() -> str:
    r = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    )
    return r.stdout.strip() or "unknown"


def log_study(results: list[OutcomeResult]) -> None:
    os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
    import mlflow

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{ROOT}/mlflow.db"))
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(ROOT / "mlartifacts").as_uri())
    mlflow.set_experiment(EXPERIMENT)
    stamp = pd.Timestamp.now(tz="UTC")
    with mlflow.start_run(run_name=f"study-{stamp:%Y%m%d-%H%M}"):
        mlflow.set_tags(
            {"git_commit": _commit(), "trigger": os.environ.get("GITHUB_EVENT_NAME", "local")}
        )
        mlflow.log_artifact(str(CONFIG))
        for r in results:
            with mlflow.start_run(run_name=r.name, nested=True):
                s = r.summary
                mlflow.set_tags({"verdict": s["verdict"], "data_through": s["data_through"]})
                mlflow.log_params(r.params)
                metrics = {
                    "effect_pct": s["effect_pct"],
                    "ci_low_pct": s["ci_pct"][0],
                    "ci_high_pct": s["ci_pct"][1],
                    "p_value": s["p_value"],
                    "placebo_year_pct": s["placebo_year_pct"],
                    "drift_adjusted_pct": s["drift_adjusted_pct"],
                    "breakdown_m": s["breakdown_m"],
                    "n_treated": s["n_treated"],
                    "n_control": s["n_control"],
                    **{f"{m}_pct": v for m, v in s["by_method_pct"].items()},
                }
                mlflow.log_metrics({k: v for k, v in metrics.items() if math.isfinite(v)})
                mlflow.log_table(r.estimates, "estimates.json")
        mlflow.log_artifacts(str(RESULTS), "results")

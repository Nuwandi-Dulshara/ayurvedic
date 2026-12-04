import json
from pathlib import Path

_STAGE_A = Path(__file__).resolve().parents[3] / "machine-learning"
MODEL_ARTIFACTS = (
    "random_forest.joblib", "svm.joblib", "logistic_regression.joblib", "best_model.joblib",
    "model_metadata.json", "model_metrics.json", "feature_schema.json", "label_mapping.json",
)


def assessment_availability():
    missing = [name for name in MODEL_ARTIFACTS if not (_STAGE_A / "models" / name).is_file()]
    quality_path = _STAGE_A / "reports" / "metrics" / "dataset_quality_report.json"
    try:
        quality = json.loads(quality_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        quality = {}
    stage_status = quality.get("status", "unknown")
    if missing:
        reason = "Required Stage A artifacts are missing."
        if stage_status == "blocked":
            reason += " The Stage A dataset did not support a validated disease classifier."
    else:
        reason = "The Stage A artifacts have not been approved for this application's inference and safety contract."
    return {"available": False, "status": "model_unavailable", "reason": reason,
            "missingArtifacts": missing, "stageAStatus": stage_status, "safetyScreeningStatus": "unavailable"}

# AyurGenix AI

AyurGenix AI includes a React frontend for Ayurvedic care coordination and a separate symptom-based prediction research workflow.

## Frontend

The frontend provides the public site and patient, doctor, and administration portals. See the [frontend README](frontend/README.md) for local setup, verification commands, API configuration, and image requirements.

## Stage A research

Stage A studies symptom-based disease prediction as a clinical decision-support research prototype.

## Research environment

Run these commands from the repository root with a verified Python 3.12 installation.

```powershell
py -3.12 -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
if ($LASTEXITCODE -ne 0) { throw "Python 3.12 is required." }
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r machine-learning/requirements.txt
.\.venv\Scripts\python.exe -m ipykernel install --sys-prefix --name ayurgenix-ai --display-name "Python (AyurGenix AI)"
```

Place the original CSV at `machine-learning/datasets/raw/symptoms.csv`. Open the notebooks in `machine-learning/notebooks/` in VS Code, select **Python (AyurGenix AI)**, and run them in filename order. The notebooks write processed CSVs to `machine-learning/datasets/processed/` and figures and quality findings to `machine-learning/reports/`. Review notebook outputs for sensitive information before sharing.

## Dataset status

The latest legacy `symptoms.csv` was recovered byte for byte from Git commit `055d27f`. It contains 1,500 rows and 1,500 distinct disease labels. Disease-level training, stratified validation, and independent testing require multiple independent examples per supported disease. The broader grouping column requires clinical review and a separate research decision about the target. The earlier version in `fde72a4` lists individual symptom descriptors and provides no patient or encounter identifiers to verify independent observations.

The current workflow ends at the split feasibility analysis. The [dataset quality report](machine-learning/reports/metrics/dataset_quality_report.json) records the evidence for that decision.

"""Start the reporting app.

Unlike the investigation app, reporting needs NO agent framework wheel and NO MLflow tracing — it is a
real approval state machine + a real Delta Share + real FinCEN-schema validation. So boot just launches
uvicorn; all Python deps are in requirements.txt (installed by the Databricks Apps runtime).
"""
from __future__ import annotations

import os

os.execvp("uvicorn", ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"])

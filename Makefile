.PHONY: setup data analyze report test app mlflow
setup:    ; uv sync --all-extras
data:     ; uv run cpricing refresh
analyze:  ; uv run cpricing analyze
report:   ; uv run cpricing report
test:     ; uv run ruff check . && uv run pytest
app:      ; uv run streamlit run app/streamlit_app.py
mlflow:   ; uv run mlflow ui --backend-store-uri sqlite:///mlflow.db

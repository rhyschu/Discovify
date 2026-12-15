FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
COPY requirements.lock.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.lock.txt && python -m pip check
COPY agent.py app.py intent.py model_config.py retrieval.py schemas.py ./
USER 65532:65532
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8091"]

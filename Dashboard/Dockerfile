FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PORT=8765
WORKDIR /app
COPY requirements-dashboard.txt ./
COPY modeling/handoff/requirements.txt modeling/handoff/requirements.txt
RUN python -m pip install --no-cache-dir -r requirements-dashboard.txt
COPY . .
EXPOSE 8765
CMD ["sh", "-c", "exec python run_dashboard.py --host 0.0.0.0 --port ${PORT:-8765}"]

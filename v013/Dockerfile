FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 MPLBACKEND=Agg MPLCONFIGDIR=/tmp/matplotlib OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /app
COPY v013/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY v013 /app/v013
COPY webapp/transit_engine.py /app/webapp/transit_engine.py
USER 10001:10001
CMD ["sh","-c","exec python -m uvicorn v013.app:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]

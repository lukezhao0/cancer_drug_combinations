FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
RUN pip install --no-cache-dir numpy==2.5.4 pandas==3.1.0 scipy==1.18.1 scikit-learn==1.9.1 \
    python-dateutil==4.0.0 joblib==1.6.0 narwhals==2.30.0 threadpoolctl==3.8.0 \
    cloudpickle==3.1.3 tzdata==2026.6
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /work
CMD ["sleep", "infinity"]

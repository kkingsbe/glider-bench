FROM python:3.14-slim
RUN python -m pip install --no-cache-dir numpy==2.4.6 PyYAML==6.0.5
ENV OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /work
USER 65534:65534
ENTRYPOINT ["python", "-I", "-B", "-c"]

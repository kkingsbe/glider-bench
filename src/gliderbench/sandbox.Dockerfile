# The `docker` sandbox for the agent's run_python code: Python, numpy and PyYAML, nothing of
# GliderBench. The only definition of this image: `gliderbench sandbox build` builds it from
# stdin and the release workflow publishes it. It has no COPY, so it needs no build context.
FROM python:3.14-slim
RUN python -m pip install --no-cache-dir numpy==2.4.6 PyYAML==6.0.5
ENV OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /work
USER 65534:65534
ENTRYPOINT ["python", "-I", "-B", "-c"]

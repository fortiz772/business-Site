# Some networks rate-limit or block Docker Hub directly; mirror.gcr.io
# (Google's public read-through Docker Hub mirror) resolves the same
# images. Override with --build-arg BASE_IMAGE=python:3.11-slim if your
# network reaches Docker Hub directly and you'd rather use it as-is.
ARG BASE_IMAGE=mirror.gcr.io/library/python:3.11-slim
FROM ${BASE_IMAGE}

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY address_import ./address_import
RUN useradd --system --uid 10002 importer
USER importer
ENTRYPOINT ["python", "-m", "address_import"]

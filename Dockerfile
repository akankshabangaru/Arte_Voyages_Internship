# The local API (app/uc2_api.py) in a container: the Inquiry Extractor, Hotel Rate Prediction and
# the Special Occasion Journey Planner. Data and trained models are not in git and not in the image; mount them:
#
#   docker build -t travel-tools-api .
#   docker run --rm -p 127.0.0.1:8001:8001 -v "${PWD}\models:/app/models:ro" travel-tools-api     (PowerShell)
#
# Without the models folder the API still runs: extraction falls back to rules only, the rate
# endpoints answer 503 and the occasion planner says "price not available".
FROM python:3.12-slim

WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

COPY src/ src/
COPY app/ app/

RUN useradd --create-home apiuser
USER apiuser
EXPOSE 8001
CMD ["python", "app/uc2_api.py", "--host", "0.0.0.0", "--port", "8001"]

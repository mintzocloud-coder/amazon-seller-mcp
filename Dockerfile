FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONTZPATH=""
WORKDIR /app
COPY requirements.txt requirements-kms.txt ./
ARG INSTALL_KMS=false
RUN if [ "$INSTALL_KMS" = "true" ]; then pip install --no-cache-dir -r requirements-kms.txt; else pip install --no-cache-dir -r requirements.txt; fi
RUN useradd --create-home --uid 10001 appuser
COPY --chown=appuser:appuser seller_backend ./seller_backend
COPY --chown=appuser:appuser automation.py ./
COPY --chown=appuser:appuser deploy/security/logging.json ./deploy/security/logging.json
USER appuser
EXPOSE 8080
CMD ["uvicorn", "seller_backend.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-access-log", "--log-config", "deploy/security/logging.json"]

# NABIZ API ve tek seferlik kurulum (init) imajı
FROM python:3.13-slim-bookworm

# SQL Server ODBC sürücüsü (Microsoft resmi deposu); libgssapi-krb5-2 sürücünün bildirmediği bağımlılık
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates gnupg libgssapi-krb5-2 \
 && curl -fsSL -o /tmp/ms.deb https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb \
 && dpkg -i /tmp/ms.deb && rm /tmp/ms.deb \
 && apt-get update \
 && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc \
 && apt-get purge -y gnupg && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

COPY config ./config
COPY src ./src
COPY scripts ./scripts
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1

EXPOSE 8000
CMD ["uvicorn", "nabiz.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

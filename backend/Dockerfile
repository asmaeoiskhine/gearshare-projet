FROM python:3.12-slim

WORKDIR /code

COPY requirements.txt .
# Délai et nouvelles tentatives : sur une connexion lente, pip peut abandonner un paquet
# ("from versions: none") alors que le paquet existe bien.
RUN pip install --no-cache-dir --default-timeout=120 --retries 10 -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

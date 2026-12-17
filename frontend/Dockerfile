FROM python:3.12-slim

WORKDIR /code

COPY requirements.txt .
# Délai et nouvelles tentatives : sur une connexion lente, pip peut abandonner un paquet
# ("from versions: none") alors que le paquet existe bien.
RUN pip install --no-cache-dir --default-timeout=120 --retries 10 -r requirements.txt

COPY app ./app

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]

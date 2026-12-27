FROM python:3.12

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY catalogo/main.py .

COPY catalogo/templates ./templates

CMD ["python", "main.py"]

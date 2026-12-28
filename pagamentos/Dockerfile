FROM python:3.12

RUN pip install flask pymongo requests

COPY main.py /main.py

COPY templates /templates

CMD ["python", "/main.py"]

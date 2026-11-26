FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir kafka-python pandas
COPY producer.py .
ENTRYPOINT ["python", "-u", "producer.py"]

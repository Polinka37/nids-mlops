FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir kafka-python pandas
COPY producer.py .
# kafka-python предупреждает о будущей смене API сериализаторов - на работу не влияет
ENV PYTHONWARNINGS=ignore::DeprecationWarning
ENTRYPOINT ["python", "-u", "producer.py"]

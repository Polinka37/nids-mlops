FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir evidently==0.7.23 "pandas<3" psycopg2-binary
COPY monitor.py .
EXPOSE 8085
CMD ["python", "-u", "monitor.py"]

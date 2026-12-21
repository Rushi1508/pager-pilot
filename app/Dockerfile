FROM python:3.12-slim
RUN pip install --no-cache-dir prometheus_client==0.21.1
COPY main.py loadgen.py /app/
WORKDIR /app
CMD ["python", "main.py"]

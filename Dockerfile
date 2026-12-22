FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m genie && mkdir /data && chown genie /data
COPY *.py *.json index.html ./
COPY photos ./photos
ENV TWIGGY_DB=/data/twiggy.db PORT=3000
USER genie
EXPOSE 3000
CMD ["sh","-c","exec uvicorn server:app --host 0.0.0.0 --port \"$PORT\""]

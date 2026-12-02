FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /data /app/data && chown -R 10001:10001 /data /app
USER 10001:10001
ENV ASSET_DIR=/data/assets DATABASE_URL=sqlite:////data/mindmap.db
EXPOSE 8000
CMD ["python","-m","mindmap.launch","--host","0.0.0.0"]

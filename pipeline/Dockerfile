# 데이터 적재·공휴일 갱신용 이미지. 저장소 루트에서 빌드한다:
#   docker build -t free-seat-pipeline:dev -f pipeline/Dockerfile .
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "psycopg[binary]==3.*" requests
COPY db/init.sql db/init.sql
COPY api/data/places.geojson api/data/places.geojson
COPY pipeline/load_places.py pipeline/fetch_holidays.py pipeline/fetch_alerts.py pipeline/
CMD ["python", "pipeline/load_places.py", "--init"]

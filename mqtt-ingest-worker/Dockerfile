# mqtt-ingest-worker/Dockerfile

# 1. 기본 이미지 설정: Python 3.11의 최소 버전 사용
FROM python:3.11-slim

# 2. 작업 디렉토리 설정
WORKDIR /app

# 3. 파이썬 의존성 파일 복사 및 설치
# asyncio-mqtt, SQLAlchemy (DB), psycopg2-binary (PostgreSQL 드라이버)가 필요합니다.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. 애플리케이션 코드 복사
# main_ingest.py 파일을 복사합니다.
COPY . .

# 5. 환경 변수 설정
# 이 서비스는 MQTT 및 DB 연결 정보를 환경 변수에서 가져옵니다.
# EXPOSE 포트는 불필요합니다 (이 서비스는 외부에서 호출되지 않음).

# 6. 컨테이너 실행 명령어
# main_ingest.py 파일의 run() 함수를 직접 호출하여 서비스를 시작합니다.
CMD ["python", "main_ingest.py"]

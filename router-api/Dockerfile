# router-api/Dockerfile

# 1. 기본 이미지 설정: Python 3.11의 최소 버전 사용
FROM python:3.11-slim

# 2. 작업 디렉토리 설정
WORKDIR /app

# 3. 파이썬 의존성 파일 복사 및 설치
# requirements.txt에 FastAPI, uvicorn, networkx 등이 포함되어 있습니다.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. 애플리케이션 코드 복사
# main.py 파일을 포함한 모든 코드를 컨테이너에 복사합니다.
COPY . .

# 5. 포트 노출
# FastAPI의 기본 포트(8000)를 노출합니다. (docker-compose.yml에서 호스트 포트와 매핑됨)
EXPOSE 8000

# 6. 컨테이너 실행 명령어
# Uvicorn을 사용하여 FastAPI 애플리케이션을 실행합니다.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

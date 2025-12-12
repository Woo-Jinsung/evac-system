# ui/Dockerfile

# 1. 기본 이미지 설정: Python 3.11의 최소 버전 사용
FROM python:3.11-slim

# 2. 작업 디렉토리 설정
WORKDIR /app

# 3. 파이썬 의존성 파일 복사 및 설치
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. 애플리케이션 코드 및 정적 파일 복사
# app.py 파일과 assets/ (도면 파일) 폴더를 복사합니다.
COPY . .

# 5. 포트 노출
# Streamlit의 기본 포트(8501)를 노출합니다.
EXPOSE 8501

# 6. 컨테이너 실행 명령어
# Streamlit 애플리케이션을 실행합니다.
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]

# tts-api/Dockerfile

# 1. 기본 이미지 설정: 사용하시던 Python 3.11 버전 유지
FROM python:3.11-slim

# 2. 작업 디렉토리 설정
WORKDIR /app

# 3. [핵심 수정] 시스템 TTS 엔진 및 필수 오디오 라이브러리 설치
# espeak-ng 뿐만 아니라 'espeak'(호환성), 'libsndfile1'(파일 저장)이 꼭 필요합니다.
RUN apt-get update && apt-get install -y --no-install-recommends \
    espeak-ng \
    espeak \
    libespeak1 \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# 4. 파이썬 의존성 파일 복사 및 설치
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 5. 애플리케이션 코드 복사 (app.py 뿐만 아니라 전체를 복사하는 것이 안전합니다)
COPY . .

# 6. 포트 노출
EXPOSE 9001

# 7. 컨테이너 실행 명령어
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "9001"]
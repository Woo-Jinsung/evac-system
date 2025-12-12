# mqtt-ingest-worker/main_ingest.py
import asyncio, json, os, signal
import contextlib
from datetime import datetime, timezone
from typing import Optional

# SQLAlchemy 및 DB 모델 (이 파일과 동일 디렉토리에 .db 및 .models_mqtt 파일이 있다고 가정)
from sqlalchemy import create_engine, Column, String, JSON, DateTime, text
from sqlalchemy.orm import sessionmaker, declarative_base

# .env 변수를 사용하여 DB 연결 문자열 구성
DATABASE_URL = "postgresql://{user}:{password}@{host}:{port}/{db}".format(
    user=os.getenv("DB_USER", "evac"),
    password=os.getenv("DB_PASS", "evac_password"),
    host=os.getenv("DB_HOST", "db"),
    port=os.getenv("DB_PORT", "5432"),
    db=os.getenv("DB_NAME", "evac_db")
)
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Measurement(Base):
    """모든 MQTT 센서 데이터를 기록하는 테이블"""
    __tablename__ = "sensor_measurement_log"
    
    id = Column(String, primary_key=True, default=lambda: os.urandom(8).hex())
    ts = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    sensor = Column(String, index=True)
    topic = Column(String)
    payload = Column(JSON) # 센서의 모든 원시 데이터 (JSON)

# MQTT client
from asyncio_mqtt import Client as MqttClient

# .env 변수를 사용하여 MQTT 연결 정보 구성
BROKER_HOST = os.getenv("MQTT_HOST", "mqtt")
BROKER_PORT = int(os.getenv("MQTT_PORT", "1883"))
SUB_TOPIC   = os.getenv("MQTT_TOPIC", "building/#") # 모든 건물 센서 데이터 구독

def ensure_tables():
    """DB에 필요한 테이블이 없으면 생성"""
    Base.metadata.create_all(bind=engine)

def save_payload(topic: str, payload: dict, sensor_hint: Optional[str] = None):
    """수신된 MQTT 페이로드를 DB에 저장 (동기 함수)"""
    db = SessionLocal()
    try:
        # 센서 ID 추출 (페이로드 또는 토픽에서 힌트 사용)
        sensor = sensor_hint or payload.get("device_id") or "UNKNOWN"
        m = Measurement(sensor=sensor, topic=topic, payload=payload)
        db.add(m)
        db.commit()
    except Exception as e:
        print(f"[DB] Error saving payload: {e}")
        db.rollback()
    finally:
        db.close()

async def handle_message(topic: str, raw: bytes):
    """수신된 메시지를 파싱하고 저장 (비동기 함수)"""
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        # JSON 파싱 실패 시 원시 데이터 기록
        payload = {"_raw_data": raw.decode("utf-8", "ignore")}
        
    # 타임스탬프가 없으면 현재 UTC 시간 추가
    if "ts" not in payload:
        payload["ts"] = datetime.now(timezone.utc).isoformat()
        
    # 동기 함수를 비동기로 실행
    await asyncio.get_event_loop().run_in_executor(
        None, save_payload, topic, payload, payload.get("device_id")
    )

async def main():
    ensure_tables()
    
    # 비동기 MQTT 클라이언트 연결 및 구독
    async with MqttClient(BROKER_HOST, BROKER_PORT) as client:
        await client.subscribe(SUB_TOPIC)
        print(f"[MQTT] Subscribed to '{SUB_TOPIC}' @ {BROKER_HOST}:{BROKER_PORT}")
        
        # 메시지 수신 대기
        async with client.unfiltered_messages() as messages:
            async for message in messages:
                try:
                    topic_str = message.topic.value
                    await handle_message(topic_str, message.payload)
                except Exception as e:
                    print(f"[MQTT] handle error: {e}")


def run():
    """Graceful shutdown을 위한 실행 래퍼 (Docker CMD용)"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    stop = asyncio.Event()
    # SIGINT/SIGTERM 신호 처리
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
        
    task = loop.create_task(main())
    
    try:
        # 종료 신호가 들어올 때까지 루프 실행
        loop.run_until_complete(stop.wait())
    finally:
        # 작업 취소 및 루프 정리
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            loop.run_until_complete(task)
        loop.close()
        print("[MQTT Ingest] Service stopped gracefully.")


if __name__ == "__main__":
    run()
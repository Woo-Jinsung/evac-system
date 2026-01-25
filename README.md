# 🏢 실시간 지능형 화재 대피 유도 시스템 (Smart Evac System)

**Smart Evac System**은 IoT 센서 데이터, 자동화 워크플로우, 그리고 LLM(대규모 언어 모델)을 결합하여 화재 발생 시 가장 안전하고 빠른 대피 경로를 실시간으로 안내하는 지능형 안전 관리 솔루션입니다.

---

## 주요 기능

* **실시간 센서 모니터링**: MQTT 브로커(Mosquitto)를 통해 온도, 연기, 불꽃 센서 데이터를 실시간으로 수집합니다.
* **지능형 상황 판단 (n8n)**: n8n 워크플로우가 수집된 데이터를 분석하여 화재 여부를 판단하고, 즉시 시스템을 비상 모드로 전환합니다.
* **동적 최단 경로 계산 (NetworkX)**: 화재가 발생한 위험 구역을 실시간으로 감지하여, 해당 구역을 제외한 최적의 대피 경로를 Dijkstra 알고리즘을 통해 계산합니다.
* **AI 기반 맞춤형 안내 멘트 (Ollama/Llama 3)**: 계산된 경로 데이터(현재 위치, 경유지, 비상구)를 기반으로 LLM이 한국어와 영어로 구성된 자연스러운 대피 안내 방송 멘트를 생성합니다.
* **하이브리드 TTS 방송 (Edge TTS)**: 생성된 멘트를 고음질의 음성으로 합성하여 실시간으로 송출합니다.
* **인터랙티브 대시보드 (Streamlit)**: 건물의 도면(SVG) 위에 현재 위치, 화재 구역, 대피 경로를 시각화하여 실시간으로 표시합니다.

---

## 시스템 아키텍처

1. **Data Layer**: PostgreSQL (TimescaleDB, PostGIS)을 사용하여 센서 로그와 건물 지도(노드/엣지) 정보를 관리합니다.
2. **Messaging Layer**: MQTT를 통해 센서 및 사용자 위치 데이터를 주고받습니다.
3. **Logic Layer**:
   * **n8n**: 센서 데이터를 기반으로 위험 수준을 판단하는 비즈니스 로직 처리.
   * **Router API**: 경로 계산 및 LLM 프롬프트 엔지니어링 수행.
4. **AI Layer**: Ollama를 통해 Llama 3 모델을 구동하고 TTS API를 통해 음성을 합성합니다.
5. **Presentation Layer**: Streamlit 기반의 UI를 통해 시각적 정보를 제공합니다.

---

## 🛠️ 기술 스택

| 분류 | 기술 |
| :--- | :--- |
| **Backend** | Python, FastAPI, NetworkX, SQLAlchemy |
| **Frontend** | Streamlit, SVG Manipulation |
| **Database** | PostgreSQL (TimescaleDB, PostGIS, pgvector) |
| **Messaging** | Eclipse Mosquitto (MQTT) |
| **AI/LLM** | Ollama (Llama 3), Edge TTS |
| **Orchestration** | n8n, Docker Compose |

---

## 시작하기

### 1. 요구 사항
* Docker 및 Docker Compose
* (선택 사항) 최신 그래픽 드라이버 (Ollama 가속용)

### 2. 실행 방법
프로젝트 루트 디렉토리에서 아래 명령어를 입력합니다.

```bash
docker-compose up -d

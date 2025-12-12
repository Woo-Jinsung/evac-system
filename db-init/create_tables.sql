-- create_tables.sql: Evac System 데이터베이스 초기화 스크립트

\set ON_ERROR_STOP on

-- 1. 필수 확장 설치 (PostGIS, TimescaleDB, pgvector)
CREATE EXTENSION IF NOT EXISTS postgis; 
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS vector; 

---------------------------------------------------------
-- 2. 센서 측정치 로깅 테이블 (TimescaleDB 적용)
---------------------------------------------------------
CREATE TABLE IF NOT EXISTS sensor_reading (
    id BIGINT NOT NULL, -- 더 이상 단독 Primary Key가 아님
    sensor_id TEXT NOT NULL,
    ts TIMESTAMPTZ NOT NULL,
    temperature DOUBLE PRECISION,
    humidity DOUBLE PRECISION,
    -- 이제 id와 ts를 모두 포함하는 복합 Primary Key를 사용
    PRIMARY KEY (id, ts) 
);


---------------------------------------------------------
-- 3. 위험 구역 폴리곤 테이블 (PostGIS 활용)
---------------------------------------------------------
CREATE TABLE IF NOT EXISTS hazard_zone (
    id SERIAL PRIMARY KEY,
    hazard_type TEXT,     -- "smoke", "gas", "heat"
    severity INT CHECK (severity BETWEEN 1 AND 5), 
    valid_from TIMESTAMPTZ, 
    valid_to TIMESTAMPTZ,   
    geom geometry(Polygon, 4326) 
);

---------------------------------------------------------
-- 4. 실내 네트워크 그래프 테이블 (pgRouting 기반)
---------------------------------------------------------
-- A. 경로 노드 테이블 (복도 교차점, 문, 계단 등)
CREATE TABLE IF NOT EXISTS indoor_nodes (
    id INT PRIMARY KEY,        -- 노드 번호 (1, 2, 3...)
    node_name TEXT,            -- 이름 (로비, 복도...)
    zone_id TEXT,              -- MQTT 토픽의 zone과 매핑 (예: 'A', 'B')
    type TEXT DEFAULT 'NORMAL',-- 'NORMAL', 'EXIT' (비상구), 'USER' (사용자 위치)
    geom geometry(Point, 4326) -- 좌표
);

-- B. 경로 엣지/간선 테이블 (통로, 복도)
CREATE TABLE IF NOT EXISTS indoor_edges (
    id SERIAL PRIMARY KEY,
    source INT REFERENCES indoor_nodes(id),
    target INT REFERENCES indoor_nodes(id),
    weight DOUBLE PRECISION DEFAULT 1.0, -- 기본 거리비용
    geom geometry(LineString, 4326)
);

---------------------------------------------------------
-- 5. AI 컨텍스트 벡터 테이블 (pgvector 사용 - RAG용)
---------------------------------------------------------
CREATE TABLE IF NOT EXISTS ctx_event (
    id BIGSERIAL PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL DEFAULT now(),
    source TEXT NOT NULL,           
    text_canonical TEXT NOT NULL,   -- LLM용 표준 텍스트 컨텍스트
    embedding vector(1024),         -- 임베딩 벡터
    meta JSONB                      
);

---------------------------------------------------------
-- 6. 구역별 센서 상태 스냅샷 (Sensor Fusion - n8n 판단용) ★ 핵심 추가 ★
---------------------------------------------------------
-- n8n이 "현재 상태"를 판단하기 위해 사용하는 성적표 테이블입니다.
-- 5가지 정보(건물, 층, 구역, 노드, 센서종류)가 모두 같으면 덮어씁니다 (Upsert).

CREATE TABLE IF NOT EXISTS zone_sensor_state (
    building_id TEXT NOT NULL,
    floor_id INT NOT NULL,
    zone_id TEXT NOT NULL,
    node_id INT NOT NULL,      -- 노드 번호 (정확한 위치 식별)
    sensor_type TEXT NOT NULL, -- 센서 종류 (smoke, temp 등)
    
    current_status TEXT NOT NULL, -- 'alarm' 또는 'normal'
    last_value DOUBLE PRECISION,  -- 마지막 측정값
    last_updated TIMESTAMPTZ DEFAULT now(),
    
    -- ★ 복합 기본키 (Composite Primary Key) 설정
    -- 이 5개 조합은 유일해야 합니다.
    PRIMARY KEY (building_id, floor_id, zone_id, node_id, sensor_type)
);
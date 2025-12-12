# router-api/main.py - Fully Automated & Data-Driven Logic
from fastapi import FastAPI, HTTPException, Body
from pydantic import BaseModel
from typing import List, Dict, Any, Optional, Union
import networkx as nx
import psycopg2
from psycopg2.extras import RealDictCursor
import os, requests, urllib.parse, re, threading

app = FastAPI(title="Evac Router API")

# =========================================================
# 1. 환경 변수
# =========================================================
DB_HOST = os.getenv("DB_HOST", "db")
DB_USER = os.getenv("POSTGRES_USER", "evac")
DB_PASS = os.getenv("POSTGRES_PASSWORD", "evac_password")
DB_NAME = os.getenv("POSTGRES_DB", "evac_db")
LLM_URL = os.getenv("LLM_URL", "http://ollama:11434")
TTS_URL = os.getenv("TTS_URL", "http://tts-api:9001")

print(f"DB_HOST : {DB_HOST} \n DB_USER : {DB_HOST} \n DB_PASS : {DB_PASS} \n DB_NAME : {DB_NAME}")

# =========================================================
# 2. 전역 상태 (Global State)
# =========================================================
G = nx.Graph()
NODE_INFO = {}           # {node_id: {'zone': 'A', 'type': 'EXIT'}}
ACTIVE_HAZARDS = set()   # 현재 위험 감지된 노드 ID 집합 (예: {3})
CURRENT_PATH = []        # 현재 계산된 최적 경로
AI_MESSAGE = "화재가 발생했습니다. 신속히 비상구로 대피하십시오. A fire has occurred. Please evacuate to the emergency exit immediately." # 현재 안내 멘트
CURRENT_USER_NODE = 1
LAST_GENERATED_PATH = None

# =========================================================
# 3. 데이터 로딩 및 초기화
# =========================================================
def get_db_conn():
    try:
        return psycopg2.connect(host=DB_HOST, database=DB_NAME, user=DB_USER, password=DB_PASS)
    except: print('error')

def load_graph():
    global G, NODE_INFO
    conn = get_db_conn()
    if not conn:
        print("⚠️ DB Connection Failed. Using empty graph.")
        return

    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        
        # 1. 노드 정보 로드 (Zone 매핑용)
        cur.execute("SELECT id, zone_id, type, node_name FROM indoor_nodes")
        G = nx.Graph()
        NODE_INFO.clear()
        for row in cur.fetchall():
            nid = int(row['id'])
            zid = row['zone_id'] if row.get('zone_id') else f"Node_{nid}"
            name = row['node_name'] if row.get('node_name') else f"{nid}번 구역"

            NODE_INFO[nid] = {
                'zone': zid, 
                'type': row['type'], 
                'name': name
            }
            G.add_node(nid)
            
        # 2. 엣지 정보 로드
        cur.execute("SELECT source, target, weight FROM indoor_edges")
        for row in cur.fetchall():
            G.add_edge(row['source'], row['target'], weight=float(row['weight']))
            
        print(f"✅ Graph Loaded: {len(G.nodes)} nodes, {len(G.edges)} edges")
    except Exception as e:
        print(f"❌ Graph Load Error: {e}")
    finally:
        if conn: conn.close()
    
    print(f"DEBUG: Loaded NODE_INFO Sample: {list(NODE_INFO.items())[:2]}")

def warmup_llm():
    """
    서버 시작 시 LLM 모델을 메모리에 로드합니다.
    로그를 통해 성공/실패 여부를 명확히 알 수 있습니다.
    """
    print("🔥 [Warmup] Checking LLM status...")
    
    try:
        # 1. 요청 전송
        # timeout=3s: 이미 로딩돼 있으면 3초 안에 답이 오고, 
        # 로딩 안 돼 있으면 3초 뒤에 Timeout 에러가 납니다.
        resp = requests.post(f"{LLM_URL}/api/generate", json={
            "model": "llama3:latest",
            "prompt": "hi", 
            "keep_alive": -1 
        }, timeout=3)
        
        if resp.ok:
            print("✅ [Warmup] Success! Model is already loaded and ready.")
        else:
            print(f"⚠️ [Warmup] Server reached but returned error: {resp.status_code}")

    except requests.exceptions.ReadTimeout:
        # ★ 이것도 성공입니다! (가장 흔한 경우)
        # 요청은 갔는데 모델 로딩하느라 답이 늦는 것이므로, 백그라운드에서 로딩이 시작된 것입니다.
        print("✅ [Warmup] Triggered successfully! (Model is loading in background...)")
        
    except requests.exceptions.ConnectionError:
        # ★ 이건 실패입니다!
        # Ollama 컨테이너가 꺼져있거나 주소가 틀린 경우입니다.
        print("❌ [Warmup] Failed! Could not connect to Ollama (Is it running?)")
        
    except Exception as e:
        print(f"❓ [Warmup] Unexpected error: {e}")

# =========================================================
# 4. AI & TTS 파이프라인 (핵심 기능 유지)
# =========================================================
def clean_text(text):
    """TTS 오류 방지를 위한 텍스트 정제 (한글/영어/숫자만 허용)"""
    return re.sub(r'[^가-힣a-zA-Z0-9\s.,!?]', '', text).strip()

def generate_guidance(path_nodes):
    """Llama 3를 호출하여 경로 기반 안내 멘트 생성 (중복 호출 방지 적용)"""
    global AI_MESSAGE, LAST_GENERATED_PATH  # 👈 전역 변수 사용 선언
    
    # [핵심 로직] 이전 경로와 현재 경로가 100% 똑같으면 아무것도 안 하고 종료
    if LAST_GENERATED_PATH == path_nodes:
        print("ℹ️ Path unchanged. Skipping LLM & TTS generation.")
        return

    # 경로가 달라졌으니, 현재 경로를 '마지막 경로'로 기억해둠
    LAST_GENERATED_PATH = list(path_nodes)  # 리스트 복사 저장

    # --- 이하 기존 로직과 동일 ---
    path_ids_str = " -> ".join(map(str, path_nodes))

    path_names = []
    for nid in path_nodes:
        name = NODE_INFO.get(nid, {}).get('name', f"{nid}번 지점")
        path_names.append(name)
    
    path_desc_str = " -> ".join(path_names)

    prompt = (
        f"### System Directive ###\n"
        f"You are an automated Emergency Evacuation Broadcast System.\n"
        f"Your output will be converted directly to speech (TTS).\n"
        f"Strictly follow the output format. Do NOT generate any introductory text or meta-comments.\n"
        f"\n"
        f"### Input Data ###\n"
        f"Path IDs: {path_ids_str}\n"
        f"Location Names: {path_desc_str}\n"
        f"\n"
        f"### Instructions ###\n"
        f"1. Produce ONE single Korean evacuation message covering the entire route from start to finish, without breaking it into segments.\n"
        f"2. Immediately after the full Korean message, produce ONE single English evacuation message covering the same full route in one continuous block.\n"
        f"3. Do NOT alternate Korean and English. The entire Korean block comes first, then the entire English block.\n"
        f"4. Use the first node as '현재 위치'.\n"
        f"5. End Korean sentences with authoritative imperatives such as '대피하십시오' or '이동하세요'.\n"
        f"6. Mandatory: Include a warning that elevators must not be used (승강기 금지).\n"
        f"7. Output ONLY the broadcast message text. No prefix, no explanations.\n"
        f"\n"
        f"### Example Style (Korean block first, English block after) ###\n"
        f"현재 위치 X번 창고에서 Y번 복도를 지나 Z번 비상구로 신속히 대피하십시오. 승강기는 절대 사용하지 마십시오.\n"
        f"From your current location, Warehouse X, proceed through Hallway Y to Emergency Exit Z. Do not use the elevator under any circumstances.\n"
        f"\n"
        f"### Generate Output strictly following this path: {path_ids_str} & Location Names: {path_desc_str} ###\n"
    )

    
    request_data = {
        "model": "llama3:latest", 
        "prompt": prompt, 
        "stream": False,
        "options": {
            "temperature": 0.2,  # 창의성 최소화 (지시사항 준수)
            "stop": ["###", "Path:"] # 엉뚱한 말 시작하려 하면 끊기
        },
        "keep_alive": -1
    }
    
    try:
        # 타임아웃 60초 유지
        res = requests.post(f"{LLM_URL}/api/generate", json=request_data, timeout=60)
        if res.ok:
            raw_text = res.json().get('response', '')
            cleaned_msg = clean_text(raw_text).replace("AI 안내", "").replace("Output", "").strip()
            # 정제된 텍스트
            new_message = clean_text(raw_text)
            
            # 메시지가 유효할 때만 업데이트
            if cleaned_msg:
                AI_MESSAGE = cleaned_msg
            else:
                AI_MESSAGE = "비상 상황입니다. 유도등을 따라 대피하십시오. Emergency! Please follow the emergency lights."
        else:
            print(f"LLM Error: {res.text}")
            AI_MESSAGE = f"화재가 발생했습니다. {path_ids_str} 경로로 대피하십시오."
            
    except Exception as e:
        print(f"LLM Fail: {e}")
        AI_MESSAGE = "비상 상황입니다. 침착하게 대피하십시오. Emergency! Please evacuate calmly."

    # TTS 호출 (메시지가 새로 생성되었을 때만 실행됨)
    try:
        safe_msg = urllib.parse.quote_plus(AI_MESSAGE)
        requests.get(f"{TTS_URL}/tts?text={safe_msg}", timeout=2)
        print(f"🔊 TTS Triggered: {AI_MESSAGE}")
    except Exception as e:
        # st.error는 UI용이므로 API 로그에는 print 사용
        print(f"TTS Error Log: {e}")

# =========================================================
# 5. 경로 재계산 로직 (자동화)
# =========================================================
def recalculate_path():
    global CURRENT_PATH, AI_MESSAGE, CURRENT_USER_NODE
    
    # 1. 출발지: 사용자 현재 위치 (동적 반영)
    start_node = CURRENT_USER_NODE
    
    # 2. 비상구 목록 찾기
    exit_nodes = [nid for nid, info in NODE_INFO.items() if info.get('type') == 'EXIT']
    
    if not exit_nodes:
        print("⚠️ No EXIT nodes defined in DB.")
        return

    # 3. 그래프 복사 (원본 G는 보존하기 위해)
    working_graph = G.copy()
    
    # 위험 지역 가중치 폭파 (100만)
    for hazard_node in ACTIVE_HAZARDS:
        if hazard_node in working_graph:
            for neighbor in working_graph.neighbors(hazard_node):
                # 길이 끊긴 건 아니지만, 지나가려면 100만 코스트가 듦
                working_graph[hazard_node][neighbor]['weight'] = 1000000.0

    # 4. Dijkstra 탐색 및 임계값(Threshold) 검사
    best_path = []
    min_cost = float('inf')
    
    # 우리가 허용할 최대 비용 (일반적인 경로는 10~20 내외임)
    # 1000이 넘는다는 건 가중치 100만짜리(불난 곳)를 밟았다는 뜻
    SAFE_THRESHOLD = 1000.0 
    
    for exit_node in exit_nodes:
        try:
            # 비용(length) 먼저 계산
            cost = nx.shortest_path_length(working_graph, start_node, exit_node, weight='weight')
            
            # [핵심 로직] 비용이 임계값보다 크면 "길 없음"으로 간주하고 무시
            if cost >= SAFE_THRESHOLD:
                continue 
            
            # 임계값 안쪽이면서, 기존보다 더 짧은 경로라면 선택
            if cost < min_cost:
                min_cost = cost
                best_path = nx.shortest_path(working_graph, start_node, exit_node, weight='weight')
                
        except nx.NetworkXNoPath:
            continue
        except Exception as e:
            print(f"Path calc error: {e}")
            continue

    # 5. 결과 업데이트
    if not best_path:
        # 갈 수 있는 모든 비상구의 비용이 1000을 넘음 -> 고립됨
        CURRENT_PATH = []
        AI_MESSAGE = "🚨 모든 대피로가 차단되었습니다. 안전한 위치에서 구조를 기다리세요. All evacuation routes are blocked. Please wait for rescue in a safe location."
        print(f"⚠️ All paths blocked (User at {start_node})")
    else:
        # 안전한 경로(비용 1000 이하) 찾음
        CURRENT_PATH = best_path
        generate_guidance(best_path)

# =========================================================
# 6. API 엔드포인트
# =========================================================

class HazardEvent(BaseModel):
    zone: str; level: str
    node_id: Optional[int] = None
    sensor: Optional[str] = None; value: Union[float, str, None] = None; ts: Optional[str] = None

class CrowdEvent(BaseModel):
    zone: str; ratio: float; 
    # (나머지 필드는 생략 가능)

class LocationEvent(BaseModel):
    zone: str          # 예: "A", "B" (센서나 비콘이 보내주는 구역 ID)
    user_id: str = "user_1" # 다중 사용자 확장성을 위해

@app.on_event("startup")
def startup():
    load_graph()
    threading.Thread(target=warmup_llm).start()

@app.post("/user/update")
def update_user_location(evt: LocationEvent):
    """n8n에서 MQTT 위치 정보를 받아 현재 노드를 갱신"""
    global CURRENT_USER_NODE

    # Zone ID ("A") -> Node ID (1) 매핑 찾기
    found_node = None
    for nid, info in NODE_INFO.items():
        if info.get('zone') == evt.zone:
            found_node = nid
            break
    
    if found_node:
        # 위치가 바뀌었을 때만 재계산
        if CURRENT_USER_NODE != found_node:
            CURRENT_USER_NODE = found_node
            print(f"📍 User moved to Node {CURRENT_USER_NODE} (Zone {evt.zone})")
            recalculate_path() # 위치 바뀌면 경로도 다시 계산해야 함!
        return {"status": "updated", "current_node": CURRENT_USER_NODE}
    
    return {"status": "ignored", "reason": "Unknown Zone"}

@app.post("/hazard/update")
def update_hazard(evt: HazardEvent):
    print(f"DEBUG: Received Input -> Zone: {evt.zone}, Node ID: {evt.node_id}, Level: {evt.level}")

    """n8n(MQTT) -> API: Zone 이름을 Node ID로 변환하여 위험 상태 갱신"""
    global ACTIVE_HAZARDS, AI_MESSAGE

    # 매핑: Zone ID ('A') -> Node ID (3)
    target_node = None
    for nid, info in NODE_INFO.items():
        if evt.node_id is not None and \
           info.get('zone') == evt.zone and \
           nid == evt.node_id:
            target_node = nid; break
    
    if target_node:
        if evt.level == 'alarm':
            ACTIVE_HAZARDS.add(target_node)
            print(f"🔥 Hazard Alarm: Node {target_node} (Zone {evt.zone})")
        else:
            ACTIVE_HAZARDS.discard(target_node)
            AI_MESSAGE = "화재가 발생했습니다. 신속히 비상구로 대피하십시오. A fire has occurred. Please evacuate to the emergency exit immediately."
            print(f"✅ Hazard Cleared: Node {target_node}")
            
        # 상태가 변했으니 즉시 경로 재계산
        recalculate_path()
        return {"status": "updated", "active_hazards": list(ACTIVE_HAZARDS)}
    
    # print(f"⚠️ Unknown Zone: {evt.zone}")
    print(f"DEBUG: Target Node NOT Found. Input: Zone={evt.zone}, Node ID={evt.node_id}")
    return {"status": "ignored", "reason": "Unknown Zone"}

@app.post("/crowd/update")
def update_crowd(evt: CrowdEvent):
    # (혼잡도 로직은 가중치만 조절하고 재계산은 선택적 - 여기서는 생략)
    return {"status": "received"}

@app.get("/route/current")
def get_current_route():
    """UI가 1초마다 호출하여 최신 경로와 안내 멘트를 가져가는 곳"""
    return {
        "is_emergency": len(ACTIVE_HAZARDS) > 0,
        "hazards": list(ACTIVE_HAZARDS) if ACTIVE_HAZARDS else [], # ⬅️ None 방지
        "path": CURRENT_PATH if CURRENT_PATH else [],               # ⬅️ None 방지
        "message": AI_MESSAGE,
        "user_node": CURRENT_USER_NODE
    }

# (UI 호환용 더미)
@app.post("/ui/ingest")
def ui_ingest(data: Dict[str, Any] = Body(...)): return {"status": "ok"}

@app.get("/health")
def health_check(): return {"status": "ok"}
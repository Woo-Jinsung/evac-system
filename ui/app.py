import streamlit as st
import requests
import time
import os
import xml.etree.ElementTree as ET
import base64

# --- [1] 설정값 ---
SAFE_SLEEP_TIME = 2       # 평상시 갱신 주기
EMERGENCY_SLEEP_TIME = 1  # 비상시 갱신 주기
REPLAY_INTERVAL = 60      # 안내방송 반복 재생 간격 (초)

# --- [2] 환경 변수 ---
API_URL = os.getenv("API_URL", "http://router-api:8000")
TTS_API_URL = os.getenv("TTS_URL", "http://tts-api:9001")

# --- [3] 사용자 제공 지도 데이터 (코드 내장) ---
USER_MAP_SVG = """
<svg width="800" height="500" xmlns="http://www.w3.org/2000/svg">
  <style>
    .node-base { fill: white; stroke: black; stroke-width: 2px; }
    .node-text { font-family: Arial, sans-serif; font-size: 20px; text-anchor: middle; dominant-baseline: central; }
    .edge { stroke: black; stroke-width: 2px; }
    .double-circle { fill: none; stroke: black; stroke-width: 2px; }
  </style>
  <rect width="100%" height="100%" fill="#f9f9f9" />
  <line x1="100" y1="100" x2="300" y2="100" class="edge" />
  <line x1="300" y1="100" x2="500" y2="100" class="edge" />
  <line x1="500" y1="100" x2="700" y2="100" class="edge" />
  <line x1="100" y1="400" x2="300" y2="400" class="edge" />
  <line x1="300" y1="400" x2="500" y2="400" class="edge" />
  <line x1="500" y1="400" x2="700" y2="400" class="edge" />
  <line x1="300" y1="100" x2="300" y2="400" class="edge" />
  <line x1="500" y1="100" x2="500" y2="250" class="edge" />
  <line x1="500" y1="250" x2="500" y2="400" class="edge" />
  <g><circle id="node_1" cx="100" cy="100" r="40" class="node-base" /><text x="100" y="100" class="node-text">1</text></g>
  <g><circle id="node_2" cx="300" cy="100" r="40" class="node-base" /><text x="300" y="100" class="node-text">2</text></g>
  <g><circle id="node_3" cx="500" cy="100" r="40" class="node-base" /><text x="500" y="100" class="node-text">3</text></g>
  <g><circle id="node_4" cx="700" cy="100" r="40" class="node-base" /><text x="700" y="100" class="node-text">4</text></g>
  <g><circle id="node_5" cx="100" cy="400" r="40" class="node-base" /><text x="100" y="400" class="node-text">5</text></g>
  <g><circle id="node_6" cx="300" cy="400" r="40" class="node-base" /><text x="300" y="400" class="node-text">6</text></g>
  <g><circle id="node_7" cx="500" cy="400" r="40" class="node-base" /><text x="500" y="400" class="node-text">7</text></g>
  <g><circle id="node_8" cx="700" cy="400" r="40" class="node-base" /><text x="700" y="400" class="node-text">8</text></g>
  <g><circle cx="500" cy="250" r="45" class="double-circle" /><circle id="node_9" cx="500" cy="250" r="40" class="node-base" /><text x="500" y="250" class="node-text">9</text></g>
</svg>
"""

# --- [4] 페이지 설정 ---
st.set_page_config(page_title="Smart Evac System", layout="wide")
st.markdown("""
    <style>
        .stApp { background-color: #f0f2f6; }
        h1 { color: #333; text-align: center; margin-bottom: 20px; }
        .map-container { display: flex; justify-content: center; margin-top: 20px; }
        .map-container img { max-width: 100%; height: auto; box-shadow: 0 4px 8px rgba(0,0,0,0.1); border-radius: 10px; }
    </style>
""", unsafe_allow_html=True)

# --- [5] 지도 처리 함수 ---
def get_colored_map_str(is_emergency, hazards, path_nodes, current_user_node):
    try:
        tree = ET.ElementTree(ET.fromstring(USER_MAP_SVG))
        root = tree.getroot()

        STYLE_EXIT = "fill: #00ff00; stroke: #004400; stroke-width: 5px;"
        STYLE_USER = "fill: #0000ff; stroke: #000044; stroke-width: 5px;"
        STYLE_HAZARD = "fill: #ff0000; stroke: #880000; stroke-width: 6px;"
        
        EXIT_NODE_ID = 9

        for elem in root.iter():
            elem_id = elem.get('id')
            if not elem_id: continue
            try:
                if elem_id.startswith("node_"):
                    node_num = int(elem_id.split('_')[1])
                else: continue
            except: continue

            if not is_emergency:
                if node_num == EXIT_NODE_ID: elem.set('style', STYLE_EXIT)
                elif node_num == current_user_node: elem.set('style', STYLE_USER)
            else:
                if node_num == EXIT_NODE_ID: elem.set('style', STYLE_EXIT)
                elif node_num in hazards: elem.set('style', STYLE_HAZARD)
                elif node_num in path_nodes: elem.set('style', STYLE_USER)
                elif not path_nodes and node_num == current_user_node: elem.set('style', STYLE_USER)

        return ET.tostring(root, encoding='unicode')
    except Exception as e:
        return f'<svg width="400" height="100"><text x="10" y="50" fill="red" font-size="20">Map Error: {str(e)}</text></svg>'

# --- [6] 메인 UI 루프 ---
st.title("🏢 실시간 스마트 대피 안내 시스템")

status_area = st.empty()
map_area = st.empty()
info_area = st.empty()
# audio_player = st.empty() # Streamlit 오디오 플레이어 대신 HTML5 Audio 사용

# 세션 상태 초기화
if 'last_msg' not in st.session_state:
    st.session_state['last_msg'] = ""
if 'last_played_time' not in st.session_state:
    st.session_state['last_played_time'] = 0

# ★ [추가됨] HTML5 Audio 태그 컨테이너 (보이지 않게 배치)
# st.empty()를 사용해 매번 새로운 HTML을 주입하여 브라우저가 "새 파일"로 인식하게 함
audio_html_container = st.empty()

while True:
    try:
        res = requests.get(f"{API_URL}/route/current", timeout=2)
        
        if res.status_code == 200:
            data = res.json()
            
            is_emergency = data.get('is_emergency', False)
            hazards = data.get('hazards', []) or []
            path = data.get('path', []) or []
            message = data.get('message', "") or ""
            user_node = data.get('user_node', 1)
            
            map_svg_str = get_colored_map_str(is_emergency, hazards, path, user_node)
            b64_map = base64.b64encode(map_svg_str.encode('utf-8')).decode("utf-8")
            map_html = f'<div class="map-container"><img src="data:image/svg+xml;base64,{b64_map}"/></div>'

            if not is_emergency:
                status_area.success(f"✅ 현재 상황: 안전 (Normal) - 현재 위치: {user_node}번 구역")
                map_area.markdown(map_html, unsafe_allow_html=True)
                info_area.empty()
                audio_html_container.empty() # 오디오 태그 제거
                st.session_state['last_msg'] = ""
                time.sleep(SAFE_SLEEP_TIME)
            else:
                status_area.error(f"🔥 [비상] 화재 발생! (위험 구역: {hazards})")
                map_area.markdown(map_html, unsafe_allow_html=True)
                info_area.warning(f"🗣️ AI 안내: {message}")
                
                # --- 1분 간격 반복 재생 로직 ---
                current_time = time.time()
                should_play = False
                
                if message != st.session_state['last_msg']:
                    should_play = True
                    print("🔊 New message detected.")
                elif (current_time - st.session_state['last_played_time']) >= REPLAY_INTERVAL:
                    should_play = True
                    print("⏰ Replay interval reached. Playing again.")

                if message and should_play:
                    try:
                        # TTS API 호출
                        tts_res = requests.get(f"{TTS_API_URL}/tts", params={"text": message}, timeout=10)
                        if tts_res.status_code == 200:
                            # MP3 바이너리를 Base64로 변환
                            audio_b64 = base64.b64encode(tts_res.content).decode('utf-8')
                            
                            # ★ [핵심 수정] HTML5 <audio> 태그 + autoplay 속성 사용
                            # timestamp를 쿼리로 붙여 브라우저 캐싱 방지
                            audio_html = f"""
                                <audio autoplay>
                                    <source src="data:audio/mpeg;base64,{audio_b64}" type="audio/mpeg">
                                    Your browser does not support the audio element.
                                </audio>
                                <script>
                                    // 오디오 요소가 로드되면 즉시 재생 시도 (크롬 정책 우회 시도)
                                    var audio = document.querySelector("audio");
                                    if (audio) {{
                                        audio.volume = 1.0;
                                        audio.play().catch(error => {{
                                            console.log("Autoplay prevented by browser:", error);
                                        }});
                                    }}
                                </script>
                            """
                            # 기존 태그를 지우고 새로 삽입해야 재생됨
                            audio_html_container.empty()
                            time.sleep(0.1)
                            audio_html_container.markdown(audio_html, unsafe_allow_html=True)
                            
                            st.session_state['last_msg'] = message
                            st.session_state['last_played_time'] = current_time
                    except Exception as e:
                        print(f"TTS Play Error: {e}")
                
                time.sleep(EMERGENCY_SLEEP_TIME)
        else:
            status_area.warning("API 연결 대기 중...")
            time.sleep(SAFE_SLEEP_TIME)

    except Exception as e:
        status_area.error(f"🚨 서버 연결 실패: {API_URL}\n\n원인: {e}")
        time.sleep(SAFE_SLEEP_TIME)
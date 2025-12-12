# tts-api/app.py - Hybrid Voice Generation (Mixing KR & EN)
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
import edge_tts
import os
import uuid
import re
import asyncio

app = FastAPI(title="Edge TTS API (Hybrid)")

# 성우 설정
VOICE_KO = "ko-KR-SunHiNeural"      # 한국어
VOICE_EN = "en-US-AriaNeural"       # 영어

def split_and_group_text(text):
    """
    텍스트를 문장 단위로 쪼개고, 언어별로 그룹화합니다.
    예: "안녕. Hello." -> [("안녕.", KO), ("Hello.", EN)]
    """
    # 1. 문장 부호(. ! ? 줄바꿈) 기준으로 텍스트 분리
    # (Regex: 문장부호를 포함해서 분리)
    chunks = re.split(r'([.!?\n]+)', text)
    
    grouped_segments = []
    current_text = ""
    current_lang = None
    
    for chunk in chunks:
        if not chunk.strip():
            continue
            
        # 현재 조각의 언어 감지
        # 한글이 포함되어 있으면 KO, 아니면 EN
        is_korean = bool(re.search('[가-힣]', chunk))
        lang = VOICE_KO if is_korean else VOICE_EN
        
        # 첫 시작이거나, 이전 문장과 언어가 같다면 -> 이어 붙임 (API 호출 최소화)
        if current_lang is None:
            current_lang = lang
            current_text += chunk
        elif current_lang == lang:
            current_text += " " + chunk
        else:
            # 언어가 바뀌면 이전 그룹 저장하고 새로 시작
            grouped_segments.append((current_text.strip(), current_lang))
            current_text = chunk
            current_lang = lang
            
    # 마지막 남은 텍스트 처리
    if current_text:
        grouped_segments.append((current_text.strip(), current_lang))
        
    return grouped_segments

async def generate_segment_audio(text, voice, index, base_id):
    """개별 문장 세그먼트를 오디오 파일로 생성"""
    filename = f"/tmp/{base_id}_{index}.mp3"
    try:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(filename)
        return filename
    except Exception as e:
        print(f"⚠️ Segment Error ({text[:10]}...): {e}")
        return None

@app.get("/tts")
async def tts(text: str = Query(...)):
    request_id = str(uuid.uuid4())
    
    try:
        # 1. 언어별로 문장 그룹화
        segments = split_and_group_text(text)
        print(f"🎤 TTS Logic: {len(segments)} segments detected.")
        
        # 2. 병렬로 오디오 생성 (속도 향상)
        tasks = []
        for i, (seg_text, seg_voice) in enumerate(segments):
            print(f"   [{i+1}] Voice: {'KO' if seg_voice==VOICE_KO else 'EN'} | Text: {seg_text[:20]}...")
            tasks.append(generate_segment_audio(seg_text, seg_voice, i, request_id))
        
        audio_files = await asyncio.gather(*tasks)
        
        # 3. 오디오 파일 하나로 합치기 (Concatenate)
        final_output = f"/tmp/{request_id}_merged.mp3"
        
        with open(final_output, 'wb') as outfile:
            for wav_file in audio_files:
                if wav_file and os.path.exists(wav_file):
                    with open(wav_file, 'rb') as infile:
                        outfile.write(infile.read())
                    # 사용한 임시 파일 삭제
                    os.remove(wav_file)
        
        # 4. 최종 파일 반환
        if not os.path.exists(final_output):
            return {"error": "Audio generation failed"}
            
        return FileResponse(final_output, media_type="audio/mpeg")
        
    except Exception as e:
        print(f"❌ Critical Error: {e}")
        return {"error": str(e)}

@app.get("/health")
def health():
    return {"status": "ok", "mode": "hybrid-stitching"}
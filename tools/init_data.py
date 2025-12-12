import psycopg2
import os

# 환경 변수 또는 기본값 사용
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = "5432"
DB_USER = "evac"
DB_PASS = "evac_password"
DB_NAME = "evac_db"

def init_db():
    conn = None
    try:
        conn = psycopg2.connect(host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASS, database=DB_NAME)
        cur = conn.cursor()
        print("🔄 Initializing Hand-Drawn Map Data...")

        # 1. 초기화
        cur.execute("TRUNCATE indoor_edges, indoor_nodes CASCADE;")

        # 2. 노드 데이터 (손그림 1~9번)
        # zone_id는 MQTT 토픽과 매핑됩니다.
        nodes_sql = """
        INSERT INTO indoor_nodes (id, node_name, zone_id, type) VALUES
        (1, '1번 창고', 'A', 'USER'),
        (2, '2번 복도', 'A', 'NORMAL'),
        (3, '3번 로비', 'A', 'NORMAL'),
        (4, '4번 화장실', 'A', 'NORMAL'),
        (5, '5번 화장실', 'A', 'NORMAL'),
        (6, '6번 복도', 'A', 'NORMAL'),
        (7, '7번 로비', 'A', 'NORMAL'),
        (8, '8번 창고', 'A', 'NORMAL'),
        (9, '9번 비상구', 'A', 'EXIT');
        """
        cur.execute(nodes_sql)

        # 3. 엣지 데이터 (연결 구조)
        # 가로: 1-2-3-4, 5-6-7-8
        # 세로: 2-6, 3-9-7
        edges_sql = """
        INSERT INTO indoor_edges (source, target, weight) VALUES
        (1, 2, 1.0), (2, 1, 1.0),
        (2, 3, 1.0), (3, 2, 1.0),
        (3, 4, 1.0), (4, 3, 1.0),
        (5, 6, 1.0), (6, 5, 1.0),
        (6, 7, 1.0), (7, 6, 1.0),
        (7, 8, 1.0), (8, 7, 1.0),
        (2, 6, 1.0), (6, 2, 1.0),
        (3, 9, 1.0), (9, 3, 1.0),
        (9, 7, 1.0), (7, 9, 1.0);
        """
        cur.execute(edges_sql)

        conn.commit()
        print("✅ Map Data Initialized Successfully!")
        
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        if conn: conn.close()

if __name__ == "__main__":
    init_db()
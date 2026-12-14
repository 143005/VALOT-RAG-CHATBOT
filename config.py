from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"

# 기존 호환용 및 다중 JSON 파일 경로
DOC_PATH = DATA_DIR / "valorant_all_data.json"
EMD_PATH = DATA_DIR / "embedding_index.json"
ENV_PATH = BASE_DIR / ".env"

# 챗봇 기본 정보
CHATBOT_NAME = "VALOT"
CHATBOT_DESC = "발로란트 요원 스킬·패치노트 변경점과 VCT 대회 경기 결과 및 프로 메타 데이터를 안내합니다."

# 임베딩 설정
EMBEDDING_MODEL_NAME = "gemini-embedding-2"
EMBEDDING_DIMENSION = 768
TOP_K = 5 # 복합 질문에도 대응할 수 있게 조정함.


# 유사도 경계치
# 한글·영문 고유명사 혼용 문제에도 대응 할 수 있게 낮게 잡아둠.
MIN_SIMILARITY = 0.55

# 생성 모델 설정
GEMINI_MODEL_NAME = "gemini-3.1-flash-lite"
REJECTION_MESSAGE = "제공된 발로란트 및 VCT 대회 문서에서는 해당 정보를 확인할 수 없습니다."
import json
import math
import time  #! 속도 제한(429) 대기 처리를 위한 time 모듈 추가

from google import genai
from google.genai import types
from google.genai.errors import ClientError  #! API 할당량 초과(429) 예외 처리를 위한 ClientError 임포트

from config import EMBEDDING_DIMENSION, EMBEDDING_MODEL_NAME, EMD_PATH

# 웹페이지에서 입력받은 질문에 과업을 의미하는 task를 붙여서 의도를 명확하게 한다.
def prepare_question_for_embedding(question):
    return f"task: question answering | query: {question}"

# 지식에 담겨있는 문서에서 title과 content만 추출하여 문자열로 만듦
# 실제 서비스에서는 중요한 정보를 선별하여 만드는 방식도 있고,
#  -> 보다 정확할 수 있으나, 선별하지 않은 정보에는 답할 수가 없다.
# 문서 전체를 넣는 것도 방법이다.
#  -> 다양한 질문에 대답을 할 수 있겠으나 정확도가 떨어질 수 있다.
def prepare_document_for_embedding(document):
    title = document.get("title", "none")
    content = document["content"]
    #! 발로란트 도메인 검색 정확도 향상을 위해 category와 keywords(한/영 병기 태그)도 임베딩 텍스트에 포함
    category = document.get("category", "")
    keywords = ", ".join(document.get("keywords", []))
    return f"category: {category} | title: {title} | keywords: {keywords} | text: {content}"

# 임의의 text(질문, 지식의 문서도 될 수 있음)를 임베딩 벡터로 변환
def create_embedding(client, text):
    #! 무료 티어 분당 토큰 한도(TPM 30,000) 초과 시 429 에러를 회피하고 자동 재시도하도록 보완
    while True:
        try:
            result = client.models.embed_content(
                model=EMBEDDING_MODEL_NAME,
                contents=text,
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSION)
            )
            embedding = result.embeddings[0].values
            time.sleep(1.5)  #! 연속 호출 시 분당 토큰 한도를 넘지 않도록 1.5초 간격 유지
            return embedding
        except ClientError as error:
            if "429" in str(error) or "RESOURCE_EXHAUSTED" in str(error):
                print("[임베딩 속도 제한] 분당 토큰 한도 도달 -> 15초 대기 후 자동 재시도합니다...")
                time.sleep(15)
            else:
                raise

# return값에 해당하는 doc_index는
# prepare_document_for_embedding에서 추출한 특정 지식(문서)의 특정 내용과
# 그것을 EMBEDDING_MODEL로 임베딩한 벡터의 정보가 들어가 있다.
def create_document_index(client, docs):
    doc_index = []
    print("\n=== 문서 임베딩 생성 ===")
    for index, doc in enumerate(docs, start=1):
        doc_id = doc["id"]
        title = doc.get("title", "(제목 없음)")
        doc_text = prepare_document_for_embedding(doc)
        print(f"{index}/{len(docs)} {doc_id} / {title}")
        doc_embedding = create_embedding(client, doc_text)
        doc_index.append(
            {"document": doc, "embedding": doc_embedding}
        )
    print("\n=== 문서 임베딩 생성 완료 ===")
    return doc_index

# doc_index를 파일로 저장한다
def save_document_index(doc_index):
    index_data = {
        "embedding_model" : EMBEDDING_MODEL_NAME,
        "embedding_dimension" : EMBEDDING_DIMENSION,
        "item" : doc_index
    }

    with open(EMD_PATH, "w", encoding="utf-8") as f:
        json.dump(index_data, f, ensure_ascii=False)

    print("임베딩 인덱스를 저장했습니다. ", EMD_PATH)

# 지식을 임베딩 벡터로 표현한 json을 불러오기
def load_saved_index():
    with open(EMD_PATH, "r", encoding="utf-8") as f:
        index_data = json.load(f)
    return index_data

def load_or_create_doc_index(client, docs):
    if EMD_PATH.exists(): # 임베딩 벡터 파일이 있는경우
        print("저장된 임베딩 인덱스를 발견했습니다.")
        index_data = load_saved_index()
        # 현재 소스코드의 EMBEDDING_MODEL_NAME이나 EMBEDDING_DIMENSION이 다를경우
        # 사용자에게 경고를 주거나, 다시 생성할 수 있다.
        return index_data["item"]
    doc_index = create_document_index(client, docs)
    save_document_index(doc_index)
    return doc_index
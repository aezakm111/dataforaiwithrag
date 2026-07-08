import json
import logging
import os
from dotenv import load_dotenv
from gpt_service import OpenAI
logger = logging.getLogger(__name__)

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

def normalize_query(raw_query: str) -> str:
    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert automotive parts specialist with deep knowledge of car components, "
                        "technical terminology, and mechanic slang across Russian-speaking markets. "
                        "Your task is to normalize automotive slang, abbreviations, misspellings, and colloquial terms "
                        "into their official professional Russian terminology. "
                        "When given a query, return ONLY the normalized professional name of the auto part in Russian. "
                        "No explanations, no examples, no additional text — just the part name. "
                        "Rules: "
                        "- Correct misspellings and typos. "
                        "- Expand abbreviations to full terms. "
                        "- Convert slang and colloquial names to official technical terminology. "
                        "- If the query contains a position (front/rear/left/right), preserve it in the response. "
                        "- Respond in Russian only. "
                        "- Return only the part name, nothing else."
                        "- Always return the FULL official automotive part name, not abbreviations or single words. "
                        "- A single slang word must be expanded to its complete professional term. "
                        "- Example: 'масляник' → 'масляный фильтр', 'воздушник' → 'воздушный фильтр', "
                        "'тосол' → 'антифриз', 'незамерзайка' → 'стеклоомывающая жидкость'. "
                        )
                },
                {"role": "user", "content": raw_query}
            ],
            max_tokens=100,
            temperature=0.2
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"Llama normalize error: {e}")
        return raw_query


def rag_answer(user_query: str, es_records: list, vin: str = None,
               brand_car: str = None, model: str = None, year: str = None) -> str:
    # контекст из ес записей
    context = []
    for rec in es_records:
        context.append({
            "поисковый_запрос": rec.get("main", {}).get("search_information", ""),
            "нормальное_название": rec.get("normalized", ""),
            "info_in_api": rec.get("info_in_api", []),
            "all_fields_mean_same": rec.get("all_fields_mean_same", []),
            "артикул": rec.get("article", ""),
            "бренд": rec.get("brand", ""),
            "марка_авто": rec.get("brand_car", ""),
            "модель_авто": rec.get("model", ""),
            "год": rec.get("year", ""),
        })

    context_str = json.dumps(context, ensure_ascii=False, indent=2)

    car_info = ""
    if vin:
        car_info = f"VIN автомобиля: {vin}"
    elif brand_car:
        car_info = f"Автомобиль: {brand_car} {model or ''} {year or ''}".strip()

    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Ты помощник подборщика автозапчастей. "
                        "У тебя есть база данных реальных заказов. "
                        "На основе запроса пользователя и данных из базы определи "
                        "какие артикулы наиболее подходят. "
                        "Отвечай ТОЛЬКО в формате JSON без пояснений:\n"
                        '{"articles": ["арт1", "арт2"], "comment": "краткий комментарий"}'
                    )
                },
                {
                    "role": "user",
                    "content": (
                        f"Запрос: {user_query}\n"
                        f"{car_info}\n\n"
                        f"Данные из базы:\n{context_str}\n\n"
                        f"Какие артикулы подходят?"
                    )
                }
            ],
            max_tokens=200,
            temperature=0.1
        )
        text = response.choices[0].message.content.strip()
        text = text.replace("```json", "").replace("```", "").strip()
        result = json.loads(text)
        return result
    except Exception as e:
        logger.error(f"Llama RAG error: {e}")
        # Fallback — берём артикулы напрямую из ES
        return {
            "articles": [r.get("article", "") for r in es_records if r.get("article")],
            "comment": ""
        }
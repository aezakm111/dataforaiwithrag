import json
import os
from openai import OpenAI
from dotenv import load_dotenv
from collections import defaultdict

load_dotenv()

INPUT_FILE  = "dataset_normalizedF.json"
OUTPUT_JSON = "dataset_finetune.json"
OUTPUT_JSONL = "dataset_finetune.jsonl"
OPENAI_KEY   = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
gpt_client   = OpenAI(api_key=OPENAI_KEY)

SYSTEM_PROMPT = """Ты помощник подборщика автозапчастей. Твоя задача — помочь найти нужную запчасть.Если запчасть имеет варианты (левый/правый, передний/задний) — уточни что именно нужно.Если уточнение не требуется — сразу выдай все данные по запчасти.Отвечай кратко и по делу."""


def generate_clarification_question(search_info: str, clarification_question: str) -> str:
    if clarification_question:
        return clarification_question

    try:
        response = gpt_client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "Ты эксперт по автозапчастям. Сгенерируй короткий уточняющий вопрос для подборщика. Только вопрос, без лишних слов."
                },
                {
                    "role": "user",
                    "content": f"Запчасть: {search_info}"
                }
            ],
            max_tokens=50,
            temperature=0.1
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"[GPT ERROR] {e}")
        return "Уточните параметры запчасти."

def build_assistant_content(records: list) -> list:
    all_data = []
    seen = set()
    for rec in records:
        for item in rec.get("all_fields_mean_same", []):
            if item and item not in seen:
                seen.add(item)
                all_data.append(item)
    return all_data
def main():
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    groups = defaultdict(list)
    for rec in dataset:
        key = rec.get("main", {}).get("search_information", "")
        if key:
            groups[key].append(rec)

    finetune_data = []

    # ОТКРЫВАЕМ jsonl ОДИН РАЗ
    with open(OUTPUT_JSONL, "w", encoding="utf-8") as f_jsonl:

        for i, (search_info, records) in enumerate(groups.items()):
            print(f"[{i + 1}/{len(groups)}] '{search_info}'")

            needs_clarification = any(
                rec.get("main", {}).get("needs_clarification", False)
                for rec in records
            )

            clarification_question = None
            for rec in records:
                if rec.get("clarification_question"):
                    clarification_question = rec.get("clarification_question")
                    break

            assistant_content = build_assistant_content(records)

            if needs_clarification and clarification_question:
                entry = {
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": search_info},
                        {"role": "assistant", "content": clarification_question},
                        {"role": "user", "content": search_info},
                        {"role": "assistant", "content": ", ".join(assistant_content)}
                    ]
                }
            else:
                entry = {
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": search_info},
                        {"role": "assistant", "content": json.dumps(assistant_content, ensure_ascii=False)}
                    ]
                }

            # добавляем в JSON (массовый файл)
            finetune_data.append(entry)

            # 👉 ПИШЕМ В JSONL (ПОСТРОЧНО)
            f_jsonl.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # сохраняем обычный JSON
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(
            finetune_data,
            f,
            ensure_ascii=False,
            indent=2
        )

    print("\n✅ Готово!")
    print(f"JSON:  {OUTPUT_JSON}")
    print(f"JSONL: {OUTPUT_JSONL}")
    print(f"Записей для fine-tuning: {len(finetune_data)}")

if __name__ == "__main__":
    main()
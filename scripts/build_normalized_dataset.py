
import json
import time
import re
import pandas as pd
import os
import datetime
from openai import OpenAI
from rapidfuzz import fuzz
from dotenv import load_dotenv

load_dotenv()

from services.phaeton import get_name_by_article, search_with_analogs
from services.elasticsearch import bulk_upload

EXCEL_FILE = r"C:\Users\azham\Desktop\Phaeton\datawithAI\Вячеслав (1).xlsx"
OUTPUT_JSON   = "dataset_normalizedF.json"
OUTPUT_NDJSON = "dataset_normalizedF.ndjson"
ES_INDEX      = "parts_normalized"
DELAY         = 0.3
MATCH_THRESHOLD = 70
OPENAI_KEY      = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL    = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
gpt_client      = OpenAI(api_key=OPENAI_KEY)

POSITION_WORDS = {
    "передние", "передний", "передняя", "перед",
    "задние", "задний", "задняя", "зад",
    "левый", "левая", "левые", "лево",
    "правый", "правая", "правые", "право",
    "верхний", "верхняя", "верхние",
    "нижний", "нижняя", "нижние",
    "внутренний", "внешний", "наружный"
}

SYSTEM_PROMPT = """Rules for auto parts normalization and clarification:

1. Split multiple parts
If query contains multiple parts separated by:
"и", ",", "/", ";", "+"
Split into separate parts.
Examples:
"колодки и диски"
→ 2 parts
"амортизаторы, пружины"
→ 2 parts

---

2. Normalize each part independently
Return normalized automotive part name.
Examples:
"стойки"
→ "амортизатор"
"масляник"
→ "масляный фильтр"

2.1 Semantic automotive normalization

Normalization must be semantic, not literal.

Convert slang, abbreviations, workshop terminology,
alternative names, colloquial expressions,
brand-specific wording and unofficial part names
to the most commonly used automotive catalog term.

Use the canonical automotive part name whenever it can
be reasonably inferred from the query.

Preserve important product identifiers that affect search relevance,
including brands, product lines, technologies,
and meaningful descriptors.

Do not over-generalize or over-shorten part names.

Avoid returning generic terms when a more specific
automotive part name can be inferred.

The normalized value should be:
- searchable in automotive catalogs
- specific enough for accurate matching
- semantically equivalent to the user's intent
- preserving important brand or product information when present

If the query already contains the correct catalog name,
keep it unchanged.
-----

3. Detect positional attributes already specified
Detect:
- front/rear
- left/right
- upper/lower
- inner/outer
Fields:
"front_rear_specified": true/false
"left_right_specified": true/false
Examples:
"передний амортизатор"
→ front_rear_specified = true
"левый рычаг"
→ left_right_specified = true

---

4. Determine whether clarification is needed

Clarification is ONLY allowed for physical positioning ambiguity.

You may ask clarification ONLY if missing:
- front/rear
- left/right
- upper/lower
- inner/outer

DO NOT ask clarification about:
- quantity
- vehicle brand
- vehicle model
- vehicle year
- engine type
- product subtype (filter, sensor, belt, spark plug, etc.)
- “which exact part” when name is already a canonical automotive component

If the part is already a standard catalog component (e.g. oil filter, spark plug, fuel filter, timing belt, sensor), assume it is complete and DO NOT ask clarification.

Set:
"needs_clarification": false

ONLY set "needs_clarification": true when positional ambiguity exists.

Examples:

"колодки" → needs_clarification = true ("Передние или задние?")
"рычаг" → needs_clarification = true ("Передний/задний? Левый/правый?")
"амортизатор передний" → needs_clarification = true ("Левый или правый?")

BUT:

"масляный фильтр" → needs_clarification = false
"свеча зажигания" → needs_clarification = false
"ремень ГУР" → needs_clarification = false
"датчик импульсный" → needs_clarification = false
---

5. Auto-expand paired parts
If user specifies plural paired parts
that normally exist on both sides,
expand into separate entries.
Examples:
"передние амортизаторы"
→
[
  "амортизатор передний левый",
  "амортизатор передний правый"
]
"задние рычаги"
→
[
  "рычаг задний левый",
  "рычаг задний правый"
]
BUT:
If left/right already specified,
DO NOT expand.
Example:
"передний левый амортизатор"
→ single item only

When auto-expanding into left/right pairs,
always set:
"needs_clarification": true
"clarification_question": "Уточните — нужны оба: левый и правый? Или только один?"

Even though sides are auto-generated,
confirmation from user is still required.

---

6. Response format
{
  "parts": [
    {
      "normalized": "амортизатор передний левый",
      "needs_clarification": true,
      "clarification_question": "Уточните — нужны оба: левый и правый? Или только один?",
      "front_rear_specified": true,
      "left_right_specified": true,
      "auto_generated_side": true
    },
    {
      "normalized": "амортизатор передний правый",
      "needs_clarification": true,
      "clarification_question": "Уточните — нужны оба: левый и правый? Или только один?",
      "front_rear_specified": true,
      "left_right_specified": true,
      "auto_generated_side": true
    }
  ]
}

---

7. Important rules
- Process every split part independently
- One part may require clarification while another may not
- Keep automotive terminology concise
- Preserve already specified positions
- Do not ask clarification if all critical positions are already known
- Expand only parts that commonly have left/right pairs
- Return ONLY valid JSON, no extra text
- Remove quantity indicators from part names: "4 свечи зажигания" → "свечи зажигания", "2 амортизатора" → "амортизатор"
- Never include numbers indicating quantity in normalized names"""

def remove_quantity(text: str) -> str:
    """Убирает указания на количество из текста"""
    text = re.sub(r'^\d+\s+', '', text.strip())
    text = re.sub(r'\d+\s*(шт|штук|штуки|шт\.)\b', '', text, flags=re.IGNORECASE)
    text = re.sub(r'^\d+\s*', '', text.strip())
    text = re.sub(r'\s*\d+$', '', text.strip())
    return text.strip()

def normalize_parts_gpt(raw_query: str) -> list:
    try:
        response = gpt_client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": raw_query}
            ],
            max_tokens=500,
            temperature=0.1
        )
        text = response.choices[0].message.content.strip()
        text = text.replace("```json", "").replace("```", "").strip()
        return json.loads(text).get("parts", [])
    except Exception as e:
        print(f"  [GPT ERROR] {e}")
        return [{"normalized": raw_query, "needs_clarification": False,
                 "clarification_question": None, "position_already_specified": False}]


def words_match(part_name: str, phaeton_name: str) -> bool:
    main_q = [w for w in part_name.lower().split() if w not in POSITION_WORDS]
    main_p = [w for w in phaeton_name.lower().split() if w not in POSITION_WORDS]
    pos_q  = [w for w in part_name.lower().split() if w in POSITION_WORDS]
    pos_p  = [w for w in phaeton_name.lower().split() if w in POSITION_WORDS]

    if not main_q:
        return False

    n = len(main_q)
    min_m = 1 if n <= 1 else (2 if n <= 3 else 3)
    matches = sum(1 for wq in main_q if any(fuzz.ratio(wq, wp) >= MATCH_THRESHOLD for wp in main_p))

    if matches < min_m:
        return False
    if pos_q:
        pos_ok = sum(1 for wq in pos_q if any(fuzz.ratio(wq, wp) >= 80 for wp in pos_p))
        if pos_ok == 0:
            return False
    return True


def get_phaeton_full(article: str) -> dict:
    base = get_name_by_article(article)
    if not base:
        return {}
    brand   = base.get("brand", "")
    analogs = []
    if brand:
        for item in search_with_analogs(article, brand):
            art  = (item.get("Article") or "").strip()
            name = (item.get("Name") or "").strip()
            if art and name:
                analogs.append(f"{item.get('Brand','')} {name}".strip())
    all_names = [base.get("normalized", "")] + analogs
    return {
        "brand": brand,
        "article": base.get("article", article),
        "normalized": base.get("normalized", ""),
        "using": base.get("using", ""),
        "normalized_with_analogs": " | ".join([n for n in all_names if n]),
        "analogs": analogs
    }

def split_articles(val: str) -> list:
    parts = re.split(r'[/;|,]+', str(val).strip())
    return [p.strip() for p in parts if p.strip() and p.strip().lower() != 'nan']

def main():
    start_time = datetime.datetime.now()
    print(f"Старт: {start_time.strftime('%H:%M:%S')}")

    df = pd.read_excel(EXCEL_FILE, sheet_name="Лист2")

    has_data = df[
        df["поисковые данные"].notna() &
        df["артикул"].notna() &
        (df["артикул"].astype(str).str.strip() != "nan") &
        (df["поисковые данные"].astype(str).str.strip() != "nan")
    ].copy()

    print(f"Строк с данными: {len(has_data)}")

    dataset       = []
    phaeton_cache = {}
    gpt_cache = {}

    for i, (_, row) in enumerate(has_data.iterrows()):
        raw_query = str(row["поисковые данные"]).strip()
        raw_query = remove_quantity(raw_query)
        brand_car = str(row["марка"]).strip()            if pd.notna(row["марка"]) else ""
        model     = str(row["модель"]).strip()           if pd.notna(row["модель"]) else ""
        year      = str(row["год"]).strip()              if pd.notna(row["год"]) else ""

        articles = split_articles(row["артикул"])
        print(f"[{i+1}/{len(has_data)}] '{raw_query}' | Артикул(ы): {articles}")

        # дата файтон
        phaeton_items = {}
        for article in articles:
            if article in phaeton_cache:
                phaeton_items[article] = phaeton_cache[article]
            else:
                data = get_phaeton_full(article)
                phaeton_cache[article] = data
                time.sleep(DELAY)
                if data:
                    print(f"  ✓ {article}: {data.get('normalized', '')[:50]}")
                else:
                    print(f"  ✗ {article}: нет в Phaeton")
                phaeton_items[article] = data

        phaeton_items = {k: v for k, v in phaeton_items.items() if v}
        if not phaeton_items:
            continue

        #gpt normaliz
        if raw_query in gpt_cache:
            normalized_parts = gpt_cache[raw_query]
        else:
            normalized_parts = normalize_parts_gpt(raw_query)
            gpt_cache[raw_query] = normalized_parts
            time.sleep(0.2)
            print(f"  GPT: {[p['normalized'] for p in normalized_parts]}")

        #1 1
        if len(articles) == 1 and len(normalized_parts) == 1:
            article = articles[0]
            phaeton_data = phaeton_items.get(article, {})
            part = normalized_parts[0]
            record = {
                "main": {
                    "search_information": raw_query,
                    "needs_clarification": part.get("needs_clarification", False)
                },
                "normalized": part.get("normalized", raw_query),
                "clarification_question": part.get("clarification_question"),
                "info_in_api": list(dict.fromkeys([
                    n for n in [phaeton_data.get("normalized", "")] + phaeton_data.get("analogs", [])
                    if n and n.strip() != "-"
                ])),
                "all_fields_mean_same": list(dict.fromkeys([
                raw_query,
                part.get("normalized", raw_query),
                ] + [
                    n for n in [phaeton_data.get("normalized", "")] + phaeton_data.get("analogs", [])
                    if n and n.strip() != "-"
                ])),
                "text_for_search": f"{raw_query} {part.get('normalized', '')} {phaeton_data.get('normalized', '')} {phaeton_data.get('using', '')} {brand_car} {model} {year}".strip()
            }
            dataset.append(record)
            print(f"  → Сохранено: {article}")
            continue

        #несколько дет
        for part in normalized_parts:
            part_name = part.get("normalized", "")
            best_score = 0
            best_art = None

            for article, phaeton_data in phaeton_items.items():
                phaeton_name = phaeton_data.get("normalized", "")
                phaeton_using = phaeton_data.get("using", "")
                combined = f"{phaeton_name} {phaeton_using}".strip()
                if words_match(part_name, combined):
                    score = fuzz.token_set_ratio(part_name.lower(), combined.lower())

                    if score > best_score:
                        best_score = score
                        best_art = article

            if not best_art:
                print(f"  ⚠️  '{part_name}' — не сопоставлено")
                continue

            phaeton_data = phaeton_items.get(best_art, {})
            record = {
                "main": {
                    "search_information": raw_query,
                    "needs_clarification": part.get("needs_clarification", False)
                },
                "normalized": part.get("normalized", part_name),
                "clarification_question": part.get("clarification_question"),
                "info_in_api": list(dict.fromkeys([
                    n for n in [phaeton_data.get("normalized", "")] + phaeton_data.get("analogs", [])
                    if n and n.strip() != "-"
                ])),
                "all_fields_mean_same": list(dict.fromkeys([
                raw_query,
                part.get("normalized", raw_query),
                    ] + [
                    n for n in [phaeton_data.get("normalized", "")] + phaeton_data.get("analogs", [])
                    if n and n.strip() != "-"
                ])),
                "text_for_search": f"{raw_query} {part.get('normalized', part_name)} {phaeton_data.get('normalized', '')} {phaeton_data.get('using', '')} {brand_car} {model} {year}".strip()
            }
            dataset.append(record)
            print(f"  → '{part_name}' → {best_art} ({best_score}%)")

    print(f"\nЗаписей собрано: {len(dataset)}")

    # JSON
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(dataset, f, ensure_ascii=False, indent=2)
    print(f"Сохранено: {OUTPUT_JSON}")

    # NDJSON
    with open(OUTPUT_NDJSON, "w", encoding="utf-8") as f:
        for rec in dataset:
            f.write(json.dumps({"index": {"_index": ES_INDEX}}, ensure_ascii=False) + "\n")
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"Сохранено: {OUTPUT_NDJSON}")

    # Загр ES
    print(f"\nЗагружаем в Elasticsearch...")
    success = bulk_upload(dataset, ES_INDEX)
    if success:
        print(f"✅ Готово! Загружено в индекс '{ES_INDEX}'")
    else:
        print("⚠️ Ошибка при загрузке в ES")

    end_time = datetime.datetime.now()
    elapsed = end_time - start_time
    print(f"\nФиниш: {end_time.strftime('%H:%M:%S')}")
    print(f"Затрачено: {str(elapsed).split('.')[0]}")

if __name__ == "__main__":
    main()
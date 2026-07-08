#!/usr/bin/env python3


import json
import hashlib
from pathlib import Path
from collections import defaultdict

INPUT_DIR  = "C:/Users/azham/Desktop/Phaeton/datawithAI/data/datasetsM"
OUTPUT_DIR = "C:/Users/azham/Desktop/Phaeton/datawithAI/data/output"


def hash_content(messages):
    content_only = [
        {"role": m["role"], "content": m["content"]}
        for m in messages
        if m.get("role") in ("user", "assistant")
    ]
    canonical = json.dumps(content_only, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(canonical.encode("utf-8")).hexdigest()


def load_jsonl(filepath):
    records = []
    with open(filepath, encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                records.append((i, obj))
            except json.JSONDecodeError as e:
                print(f"  [!] Ошибка JSON в {filepath.name} строка {i}: {e}")
    return records


def main():
    input_dir  = Path(INPUT_DIR)
    output_dir = Path(OUTPUT_DIR)

    if not input_dir.exists() or not input_dir.is_dir():
        print(f"[!] Папка не найдена: {input_dir.resolve()}")
        print(f"    Проверь значение INPUT_DIR в скрипте.")
        return

    files = sorted(input_dir.glob("*.jsonl"))
    if not files:
        print(f"[!] В папке '{input_dir}' нет .jsonl файлов.")
        return

    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / "merged_unique.jsonl"
    report_file = output_dir / "duplicates_report.txt"

    seen = {}               # hash -> (filename, line_number, obj)
    duplicates = defaultdict(list)
    total_read = 0
    unique_records = []

    print(f"\n{'='*60}")
    print(f"Папка с файлами : {input_dir.resolve()}")
    print(f"Папка результата: {output_dir.resolve()}")
    print(f"Найдено файлов  : {len(files)}")
    print(f"Режим сравнения : только user + assistant (system игнорируется)")
    print(f"{'='*60}\n")

    for filepath in files:
        fname = filepath.name
        records = load_jsonl(filepath)
        print(f"  {fname}: {len(records)} записей")
        total_read += len(records)

        for line_num, obj in records:
            messages = obj.get("messages", [])
            h = hash_content(messages)

            if h not in seen:
                seen[h] = (fname, line_num, obj)
                unique_records.append(obj)
            else:
                duplicates[h].append((fname, line_num))
                first_fname, first_line, _ = seen[h]
                if len(duplicates[h]) == 1:
                    duplicates[h].insert(0, (first_fname, first_line))

    # Сохраняем уникальные записи
    with open(output_file, "w", encoding="utf-8") as f:
        for obj in unique_records:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    # Отчёт
    dup_count = len(duplicates)
    with open(report_file, "w", encoding="utf-8") as r:
        r.write("ОТЧЁТ О ДУБЛЯХ\n")
        r.write("=" * 60 + "\n\n")
        r.write(f"Режим сравнения         : user + assistant (system игнорируется)\n")
        r.write(f"Всего прочитано записей : {total_read}\n")
        r.write(f"Уникальных записей      : {len(unique_records)}\n")
        r.write(f"Групп дублей            : {dup_count}\n")
        r.write(f"Удалено дублей          : {total_read - len(unique_records)}\n\n")

        if dup_count == 0:
            r.write("Дублей не обнаружено.\n")
        else:
            r.write("ДЕТАЛИ ДУБЛЕЙ:\n")
            r.write("-" * 60 + "\n\n")
            for idx, (h, locations) in enumerate(duplicates.items(), 1):
                _, _, obj = seen[h]
                msgs = obj.get("messages", [])
                user_msg = next(
                    (m["content"][:80] for m in msgs if m.get("role") == "user"),
                    "(нет user сообщения)"
                )
                r.write(f"Дубль #{idx}:\n")
                r.write(f"  Preview: {user_msg!r}...\n")
                r.write(f"  Совпадения в {len(locations)} местах:\n")
                for fname, line_num in locations:
                    r.write(f"    - {fname}  (строка {line_num})\n")
                r.write("\n")

    print(f"\n{'='*60}")
    print(f"ИТОГО:")
    print(f"  Прочитано записей : {total_read}")
    print(f"  Уникальных        : {len(unique_records)}")
    print(f"  Групп дублей      : {dup_count}")
    print(f"  Удалено дублей    : {total_read - len(unique_records)}")
    print(f"\n  Результат  → {output_file.resolve()}")
    print(f"  Отчёт      → {report_file.resolve()}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
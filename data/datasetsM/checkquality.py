#!/usr/bin/env python3

import json
import re
from pathlib import Path
from collections import defaultdict


INPUT_FILE  = "C:/Users/azham/Desktop/Phaeton/datawithAI/data/output/merged_unique.jsonl"
OUTPUT_DIR  = "/data/datasetsM/quality_report"

MIN_ASSISTANT_LENGTH = 10

MIN_USER_LENGTH = 2


TRASH_PATTERNS = [
    (r'#REF!',                      '#REF! — битая ссылка Excel'),
    (r'^(Деталь|Автодеталь)\s*$',   'Ответ только "Деталь" / "Автодеталь"'),
    (r'^\s*\[\s*\]\s*$',            'Пустой массив []'),
    (r'^\s*$',                      'Пустое содержимое'),
    (r'null',                       'Значение null'),
    (r'\[object Object\]',          'JavaScript мусор [object Object]'),
    (r'undefined',                  'Значение undefined'),
    (r'<!DOCTYPE|<html|<body',      'HTML разметка в контенте'),
    (r'\\u0000',                    'Нулевые символы'),
]

def check_record(idx, obj, fname):

    issues = []
    messages = obj.get("messages", [])

    if not messages:
        issues.append("Нет поля 'messages'")
        return issues

    roles = [m.get("role") for m in messages]

    if "user" not in roles:
        issues.append("Нет сообщения с role='user'")

    if "assistant" not in roles:
        issues.append("Нет сообщения с role='assistant'")

    for m in messages:
        role    = m.get("role", "unknown")
        content = m.get("content", "")

        if content is None or str(content).strip() == "":
            issues.append(f"Пустой content у role='{role}'")
            continue

        content_str = str(content)

        if role == "user" and len(content_str.strip()) < MIN_USER_LENGTH:
            issues.append(f"Слишком короткий user: {repr(content_str[:50])}")

        if role == "assistant" and len(content_str.strip()) < MIN_ASSISTANT_LENGTH:
            issues.append(f"Слишком короткий assistant: {repr(content_str[:80])}")

        for pattern, label in TRASH_PATTERNS:
            if re.search(pattern, content_str, re.IGNORECASE | re.MULTILINE):
                issues.append(f"Мусор в role='{role}': {label}")

    if "system" not in roles:
        issues.append("⚠️  Нет system промпта (предупреждение)")

    return issues


def main():
    input_file = Path(INPUT_FILE)
    output_dir = Path(OUTPUT_DIR)

    if not input_file.exists():
        print(f"[!] Файл не найден: {input_file.resolve()}")
        print(f"    Проверь INPUT_FILE в скрипте.")
        return

    output_dir.mkdir(parents=True, exist_ok=True)
    report_file  = output_dir / "quality_report.txt"
    clean_file   = output_dir / "clean.jsonl"
    trash_file   = output_dir / "trash.jsonl"

    all_records   = []
    parse_errors  = []

    print(f"\n{'='*60}")
    print(f"Файл    : {input_file.resolve()}")
    print(f"Отчёт   : {output_dir.resolve()}")
    print(f"{'='*60}\n")

    # Загрузка
    with open(input_file, encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                all_records.append((i, obj))
            except json.JSONDecodeError as e:
                parse_errors.append((i, line[:80], str(e)))

    total = len(all_records)
    print(f"Прочитано записей  : {total}")
    print(f"Ошибок парсинга    : {len(parse_errors)}\n")

    # Проверка качества
    clean_records = []
    trash_records = []
    issue_stats   = defaultdict(int)

    for idx, obj in all_records:
        issues = check_record(idx, obj, input_file.name)
        # Предупреждения (⚠️) не считаются мусором
        hard_issues = [iss for iss in issues if not iss.startswith("⚠️")]

        if hard_issues:
            trash_records.append((idx, obj, issues))
            for iss in issues:
                issue_stats[iss] += 1
        else:
            clean_records.append(obj)

    # Сохраняем чистые
    with open(clean_file, "w", encoding="utf-8") as f:
        for obj in clean_records:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    # Сохраняем мусор
    with open(trash_file, "w", encoding="utf-8") as f:
        for idx, obj, issues in trash_records:
            out = {"_line": idx, "_issues": issues, **obj}
            f.write(json.dumps(out, ensure_ascii=False) + "\n")

    # Отчёт
    with open(report_file, "w", encoding="utf-8") as r:
        r.write("ОТЧЁТ О КАЧЕСТВЕ ДАТАСЕТА\n")
        r.write("=" * 60 + "\n\n")
        r.write(f"Файл                  : {input_file.name}\n")
        r.write(f"Всего записей         : {total}\n")
        r.write(f"Ошибок парсинга JSON  : {len(parse_errors)}\n")
        r.write(f"Чистых записей        : {len(clean_records)}\n")
        r.write(f"Мусорных записей      : {len(trash_records)}\n")
        r.write(f"Процент мусора        : {len(trash_records)/total*100:.1f}%\n\n")

        if parse_errors:
            r.write("ОШИБКИ ПАРСИНГА JSON:\n")
            r.write("-" * 60 + "\n")
            for line_num, snippet, err in parse_errors:
                r.write(f"  Строка {line_num}: {err}\n")
                r.write(f"  Содержимое: {snippet!r}\n\n")

        if issue_stats:
            r.write("\nТОП ПРОБЛЕМ:\n")
            r.write("-" * 60 + "\n")
            for issue, count in sorted(issue_stats.items(), key=lambda x: -x[1]):
                r.write(f"  {count:4d}x  {issue}\n")

        if trash_records:
            r.write("\n\nДЕТАЛИ МУСОРНЫХ ЗАПИСЕЙ:\n")
            r.write("-" * 60 + "\n\n")
            for idx, obj, issues in trash_records:
                msgs = obj.get("messages", [])
                user_msg = next(
                    (m["content"][:60] for m in msgs if m.get("role") == "user"),
                    "(нет)"
                )
                r.write(f"Строка {idx}:\n")
                r.write(f"  User   : {user_msg!r}\n")
                for iss in issues:
                    r.write(f"  Проблема: {iss}\n")
                r.write("\n")

    print(f"{'='*60}")
    print(f"ИТОГО:")
    print(f"  Чистых записей  : {len(clean_records)}")
    print(f"  Мусорных        : {len(trash_records)} ({len(trash_records)/total*100:.1f}%)")
    print(f"\nТОП ПРОБЛЕМ:")
    for issue, count in sorted(issue_stats.items(), key=lambda x: -x[1])[:10]:
        print(f"  {count:4d}x  {issue}")
    print(f"\n  Чистый датасет → {clean_file.resolve()}")
    print(f"  Мусор          → {trash_file.resolve()}")
    print(f"  Отчёт          → {report_file.resolve()}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
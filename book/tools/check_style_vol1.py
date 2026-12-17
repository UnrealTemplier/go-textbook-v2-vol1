#!/usr/bin/env python3
"""
Автолинтер стиля, структуры, KaTeX-безопасности и упражнений для Тома 1 (`go-textbook-v2-vol1`).

Использование:
    python3 book/tools/check_style_vol1.py sources
    python3 book/tools/check_style_vol1.py "sources/1. Пролог — от лампочки до бэкенда"
"""

import os
import re
import sys

AI_CLICHES = [
    r"в современном мире",
    r"в современном быстро меняющемся мире",
    r"в эпоху высоконагруженных",
    r"важно понимать,\s*что",
    r"стоит отметить,\s*что",
    r"давайте погрузимся",
    r"не секрет,\s*что",
    r"подводя итог",
    r"итак,\s*в этом уроке",
    r"как известно,\s*в",
    r"добро пожаловать в удивительный мир",
]

ROLEPLAY_PATTERNS = [
    r"\bмы с кеном\b",
    r"\bв моей практике\b",
    r"\bя помню\b",
    r"\bкогда я работал в bell labs\b",
    r"\bмы с деннисом\b",
]

MECH_SYMP_PATTERN = re.compile(
    r"mechanical sympathy|механическ\w+\s+сочувств\w*|механическ\w+\s+симпати\w*",
    re.I,
)

# Голые параметры $1, $2... или dollar-quoting $$ вне кода и LaTeX
BARE_PG_PARAM_RE = re.compile(r"(?<![\\A-Za-z0-9_])\$[1-9][0-9]*(?!\s*\\)")

ALLOWED_CALLOUTS = {
    "note", "tip", "info", "warning", "caution", "important", "danger",
    "check", "practice", "solution", "interview", "quote", "example",
    "abstract", "summary", "question", "bug",
}


def strip_fences_and_inline_code(text: str) -> str:
    """Удаляет fenced code blocks (в т. ч. внутри цитат/спойлеров `> `) и inline code."""
    out_lines = []
    in_fence = False
    fence_marker = ""
    for line in text.splitlines():
        unquoted = re.sub(r"^(?:\s*>\s*)+", "", line)
        stripped = unquoted.lstrip()
        m = re.match(r"^(`{3,}|~{3,})", stripped)
        if m:
            marker = m.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker[0]
            elif stripped.startswith(fence_marker * len(marker)):
                in_fence = False
                fence_marker = ""
            out_lines.append("")
            continue
        if in_fence:
            out_lines.append("")
            continue
        cleaned = re.sub(r"`[^`\n]+`", "", unquoted)
        out_lines.append(cleaned)
    return "\n".join(out_lines)


def extract_code_fences(text: str) -> list[tuple[int, str, str]]:
    """Возвращает список (start_line, lang, body) для всех fenced code blocks."""
    blocks = []
    in_fence = False
    fence_marker = ""
    fence_len = 0
    lang = ""
    start_line = 0
    buf: list[str] = []
    for idx, line in enumerate(text.splitlines(), 1):
        unquoted = re.sub(r"^(?:\s*>\s*)+", "", line)
        stripped = unquoted.lstrip()
        m = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
        if m:
            marker = m.group(1)
            rest = m.group(2).strip()
            if not in_fence:
                in_fence = True
                fence_marker = marker[0]
                fence_len = len(marker)
                lang = rest.split()[0].lower() if rest else ""
                start_line = idx
                buf = []
                continue
            elif marker[0] == fence_marker and len(marker) >= fence_len and not rest:
                in_fence = False
                blocks.append((start_line, lang, "\n".join(buf)))
                continue
        if in_fence:
            buf.append(unquoted)
    return blocks


def check_file(path: str) -> tuple[list[str], list[str], int, int]:
    """Возвращает (errors, warnings, prose_words, total_words)."""
    errors: list[str] = []
    warnings: list[str] = []

    with open(path, "r", encoding="utf-8") as f:
        raw = f.read()

    total_words = len(raw.split())
    basename = os.path.basename(path)
    is_index = bool(re.match(r"^0+\. ", basename))
    norm_path = path.replace("\\", "/")
    is_module1 = ("1. Пролог" in norm_path) or ("sources/1." in norm_path)

    no_code = strip_fences_and_inline_code(raw)
    prose_words = len(no_code.split())

    # 1. Запрет # H1 вне fenced blocks
    for idx, line in enumerate(no_code.splitlines(), 1):
        if re.match(r"^#\s+", line):
            errors.append(f"L{idx}: найден заголовок '# H1' (движок генерирует H1 из имени файла)")

    # 2. Первая непустая строка должна быть курсивным подзаголовком *...*
    non_empty = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not non_empty:
        errors.append("пустой файл")
        return errors, warnings, 0, 0
    first = non_empty[0]
    if not (first.startswith("*") and first.endswith("*") and len(first) > 4):
        errors.append("первая строка должна быть курсивным подзаголовком *...*")

    # 3. Запрет Mechanical Sympathy
    if MECH_SYMP_PATTERN.search(raw):
        errors.append("найден запрещённый штамп 'Mechanical Sympathy / механическое сочувствие'")

    # 4. Запрет ролеплея и 1-го лица
    for pat in ROLEPLAY_PATTERNS:
        if re.search(pat, no_code, re.I):
            errors.append(f"найден запрещённый ролеплей от 1-го лица: {pat}")

    # 5. Запрет AI-клише
    for pat in AI_CLICHES:
        if re.search(pat, no_code, re.I):
            errors.append(f"найдено AI-клише: {pat}")

    # 6. Не более 1 восклицательного знака '!' на урок в авторской прозе
    excl_count = 0
    for line in no_code.splitlines():
        s = line.strip()
        s = re.sub(r"^(?:>\s*)?\[![A-Za-z0-9_-]+\]", "", s)
        s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
        s = re.sub(r"!\[\[[^\]]+\]\]", "", s)
        s = s.replace("!=", "")
        excl_count += s.count("!")
    if excl_count > 1:
        errors.append(f"найдено {excl_count} восклицательных знаков '!' в прозе (в Томе 1 допускается ≤ 1)")

    # 7. KaTeX-безопасность: голые $N и нечётные $$
    no_latex = re.sub(r"\$\$[^$]+\$\$", "", no_code, flags=re.S)
    no_latex = re.sub(r"\$[^$\n]+\$", "", no_latex)
    for idx, line in enumerate(no_latex.splitlines(), 1):
        if BARE_PG_PARAM_RE.search(line):
            errors.append(f"L{idx}: обнаружен голый параметр $N вне бэктиков (сломает KaTeX)")

    if no_code.count("$$") % 2 != 0:
        errors.append("нечётное число '$$' в тексте (сломает KaTeX)")

    # 8. Валидность синтаксиса выносок
    for idx, line in enumerate(raw.splitlines(), 1):
        m = re.match(r"^\s*>\s*\[!([^\]]+)\]", line)
        if m:
            ct = m.group(1).strip().lower()
            if ct not in ALLOWED_CALLOUTS:
                errors.append(f"L{idx}: неизвестный тип выноски '[!{m.group(1)}]'")

    # 9. Отдельное правило для Модуля 1: 0 Go-кода
    if is_module1:
        for start_line, lang, _ in extract_code_fences(raw):
            if lang == "go":
                errors.append(f"L{start_line}: блок ```go запрещён в Модуле 1 (Пролог без Go)")

    # 10. Упражнения и бюджет прозы (только для обычных уроков, не 00. О разделе.md)
    if not is_index:
        sol_count = raw.count("> [!solution]")
        if sol_count < 2:
            errors.append(f"найдено только {sol_count} блоков '> [!solution]' (минимум 2)")
        if prose_words < 550:
            errors.append(f"слишком короткий урок: {prose_words} слов прозы (минимум 550, цель 900–1400)")
        elif prose_words < 900:
            warnings.append(f"ниже цели 900–1 400 слов прозы: {prose_words}w (всего {total_words}w)")
        elif prose_words > 1400:
            warnings.append(f"выше цели 900–1 400 слов прозы: {prose_words}w (всего {total_words}w)")

    return errors, warnings, prose_words, total_words


def main() -> int:
    targets = sys.argv[1:] or ["sources"]
    files: list[str] = []
    for t in targets:
        if os.path.isfile(t):
            files.append(t)
        elif os.path.isdir(t):
            for root, _, names in os.walk(t):
                for name in sorted(names):
                    if name.endswith(".md"):
                        files.append(os.path.join(root, name))
        else:
            print(f"ERROR: путь не найден: {t}", file=sys.stderr)
            return 2

    files.sort()
    total_err = 0
    total_warn = 0
    total_prose = 0
    total_words = 0

    for fp in files:
        errs, warns, pwords, twords = check_file(fp)
        total_prose += pwords
        total_words += twords
        if errs:
            total_err += len(errs)
            print(f"FAIL {fp} ({pwords}p / {twords}w):")
            for e in errs:
                print(f"  [ERR]  {e}")
        if warns:
            total_warn += len(warns)
            if not errs:
                print(f"WARN {fp} ({pwords}p / {twords}w):")
            for w in warns:
                print(f"  [WARN] {w}")

    print(
        f"\nПроверено файлов: {len(files)}, проза: {total_prose:,} слов (всего: {total_words:,}), "
        f"ошибок: {total_err}, предупреждений: {total_warn}."
    )
    return 1 if total_err > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())

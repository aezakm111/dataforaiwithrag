import logging
from rapidfuzz import fuzz
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

from config import TELEGRAM_TOKEN
from services import phaeton, elasticsearch, gpt_service
from utils.helpers import is_article, extract_vin, format_results

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["🔍 Поиск по артикулу"],
        ["🚗 Поиск по VIN + деталь"],
    ],
    resize_keyboard=True
)


def build_article_response(article: str) -> str:
    """Полный поиск по артикулу с аналогами"""
    brand_items = phaeton.search_by_article(article)
    if not brand_items:
        return f"❌ По артикулу `{article}` ничего не найдено."

    lines       = [f"🔍 *Артикул:* `{article}`\n"]
    first_brand = (brand_items[0].get("Brand") or "").strip()

    if first_brand:
        analog_items = phaeton.search_with_analogs(article, first_brand)
        if analog_items:
            formatted = format_results(analog_items)
            if formatted:
                lines.append(formatted)
                return "\n".join(lines)

    for item in brand_items:
        brand = (item.get("Brand") or "—").strip()
        name  = (item.get("Name")  or "—").strip()
        art   = (item.get("Article") or article).strip()
        lines.append(f"• *{brand}* — `{art}`\n  📦 {name}")

    return "\n\n".join(lines)


async def search_and_reply(update, context, query: str, vin: str = None,
                           brand_car: str = None, model: str = None,
                           year: str = None, engine: str = None):

#rag es->llama->phaeton->результат
    # норм Llama
    normalized   = gpt_service.normalize_query(query)
    search_term  = normalized if normalized else query

    # пров бред жесткий
    similarity = fuzz.token_set_ratio(query.lower(), search_term.lower())
    if similarity < 20:
        search_term = query

    logger.info(f"Запрос: '{query}' → '{search_term}' | VIN={vin} | {brand_car} {model} {year}")

    # серч в ES
    if vin:
        es_results = elasticsearch.search(search_term, vin=vin)
        if not es_results:
            es_results = elasticsearch.search(query, vin=vin)

    if not es_results:
        await update.message.reply_text(
            "😔 Не нашёл подходящих запчастей в базе.\n\n"
            "Эта деталь ещё не встречалась в истории заказов.\n"
            "Попробуй описать иначе или используй поиск по артикулу.",
            reply_markup=MAIN_KEYBOARD
        )
        context.user_data.clear()
        return

    # rag ллама анализирует и выбирает артикула
    rag_result = gpt_service.rag_answer(
        user_query=query,
        es_records=es_results,
        vin=vin,
        brand_car=brand_car,
        model=model,
        year=year
    )

    articles = rag_result.get("articles", [])
    comment  = rag_result.get("comment", "")

    logger.info(f"RAG выбрал артикулы: {articles} | Комментарий: {comment}")

    # если rag не выбрал берем ответ на прямую
    if not articles:
        articles = [r.get("article", "") for r in es_results[:3] if r.get("article")]

    # по артикул идет в файтон
    lines= [f"🔎 *Запрос:* _{query}_\n"]
    if comment:
        lines.append(f"💡 _{comment}_\n")

    seen = set()
    all_analog_items = []

    for art in articles[:3]:
        art = art.strip()
        if not art or art in seen:
            continue
        seen.add(art)

        brand_items = phaeton.search_by_article(art)
        if not brand_items:
            continue

        first_brand = (brand_items[0].get("Brand") or "").strip()
        if not first_brand:
            continue

        analog_items = phaeton.search_with_analogs(art, first_brand)
        if analog_items:
            all_analog_items.extend(analog_items)

    if all_analog_items:
        formatted = format_results(all_analog_items)
        if formatted:
            lines.append(formatted)

    if len(lines) <= 2:
        await update.message.reply_text(
            "😔 Не удалось получить данные из Phaeton.",
            reply_markup=MAIN_KEYBOARD
        )
        context.user_data.clear()
        return

    await update.message.reply_text(
        "\n\n".join(lines),
        parse_mode="Markdown",
        reply_markup=MAIN_KEYBOARD
    )
    context.user_data.clear()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "👋 Привет! Я бот для поиска автозапчастей Phaeton.\n\n"
        "Выбери режим поиска:",
        reply_markup=MAIN_KEYBOARD
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()

    # ── Выбор режима ────────────────────────────────────────────────────────
    if text == "🔍 Поиск по артикулу":
        context.user_data.clear()
        context.user_data["mode"] = "article"
        await update.message.reply_text(
            "Введи артикул запчасти:\n"
            "Например: `242229658` или `MBJB-KB4`",
            parse_mode="Markdown"
        )
        return

    if text == "🚗 Поиск по VIN + деталь":
        context.user_data.clear()
        context.user_data["mode"] = "vin"
        context.user_data["step"] = "vin"
        await update.message.reply_text(
            "Введи VIN номер автомобиля:\n"
            "Например: `Z8TGYKH40EM021187`",
            parse_mode="Markdown"
        )
        return



    # ── Режим: по артикулу ──────────────────────────────────────────────────
    if context.user_data.get("mode") == "article" or (
        not context.user_data.get("mode") and is_article(text)
    ):
        article = text.replace(" ", "")
        await update.message.reply_text(
            f"🔍 Ищу `{article}` и аналоги...",
            parse_mode="Markdown"
        )
        response_text = build_article_response(article)
        await update.message.reply_text(
            response_text,
            parse_mode="Markdown",
            reply_markup=MAIN_KEYBOARD
        )
        context.user_data.clear()
        return

    # ── Режим: по VIN + деталь ──────────────────────────────────────────────
    if context.user_data.get("mode") == "vin":
        step = context.user_data.get("step")

        if step == "vin":
            vin = text.strip()
            if len(vin) < 4 or not any(c.isdigit() for c in vin):
                await update.message.reply_text(
                    "❌ Некорректный VIN. Должен содержать буквы и цифры.\n"
                    "Например: `Grx121-1004135` или `Z8TGYKH40EM021187`",
                    parse_mode="Markdown"
                )
                return
            context.user_data["vin"]  = vin
            context.user_data["step"] = "part"
            await update.message.reply_text(
                f"✅ VIN принят: `{vin}`\n\n"
                "Теперь опиши какая запчасть нужна:\n"
                "⚠️ Вводи по одной детали!\n"
                "Можно на сленге или с ошибками:\n"
                "`граната передняя`, `тормозуха`, `свечи зажигания`",
                parse_mode="Markdown"
            )
            return

        if step == "part":
            vin = context.user_data.get("vin")
            await update.message.reply_text("🔍 Ищу в базе...")
            await search_and_reply(update, context, query=text, vin=vin)
            return


    # ── Fallback ─────────────────────────────────────────────────────────────
    await update.message.reply_text(
        "Выбери режим поиска 👇",
        reply_markup=MAIN_KEYBOARD
    )


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Бот запущен!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
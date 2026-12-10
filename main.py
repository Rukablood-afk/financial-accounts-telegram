import json
import math
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise ValueError("Не найден BOT_TOKEN. Добавь его в файл .env")

DATA_FILE = BASE_DIR / "transactions.json"

BTN_INCOME = "➕ Доход"
BTN_EXPENSE = "➖ Расход"
BTN_BALANCE = "💰 Баланс"
BTN_HISTORY = "📜 История"
BTN_CLEAR = "🗑 Очистить"

MENU_BUTTONS = (BTN_INCOME, BTN_EXPENSE, BTN_BALANCE, BTN_HISTORY, BTN_CLEAR)

MENU = ReplyKeyboardMarkup(
    [
        [BTN_INCOME, BTN_EXPENSE],
        [BTN_BALANCE, BTN_HISTORY],
        [BTN_CLEAR],
    ],
    resize_keyboard=True,
)

CATEGORIES = {
    "income": ["Получка", "От родаков", "Пассивный", "Другое"],
    "expense": ["Хавчик", "Компы", "Чипсы", "Другое"],
}

HELP_TEXT = (
    "Ехала кэш считать. Прописуй /start\n\n"
    "Пользуйся кнопками внизу:\n"
    "➕ Доход / ➖ Расход — добавить операцию\n"
    "💰 Баланс — сколько всего\n"
    "📜 История — последние операции\n"
    "🗑 Очистить — удалить всю историю"
)


# ---------- Работа с файлом ----------

def load_transactions():
    if not DATA_FILE.exists():
        return []
    with open(DATA_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_transactions(transactions):
    tmp_file = DATA_FILE.with_suffix(".tmp")
    with open(tmp_file, "w", encoding="utf-8") as file:
        json.dump(transactions, file, ensure_ascii=False, indent=4)
    tmp_file.replace(DATA_FILE)


def get_user_transactions(user_id):
    return [t for t in load_transactions() if t["user_id"] == user_id]


def delete_user_transactions(user_id):
    """Удаляет операции одного пользователя, остальные не трогает.
    Возвращает, сколько операций удалено."""
    transactions = load_transactions()
    remaining = [t for t in transactions if t["user_id"] != user_id]
    save_transactions(remaining)
    return len(transactions) - len(remaining)


# ---------- Вспомогательные функции ----------

def format_money(amount):
    return f"{amount:.2f} сом"


def parse_amount(text):
    """Возвращает положительное число или None, если ввод некорректный."""
    try:
        amount = float(text.replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(amount) or amount <= 0:
        return None
    return round(amount, 2)


def category_keyboard(op_type):
    """Делает кнопки категорий по две в ряд."""
    buttons = [
        InlineKeyboardButton(name, callback_data=f"cat:{name}")
        for name in CATEGORIES[op_type]
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(rows)


def confirm_clear_keyboard():
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("Да, удалить", callback_data="clear:yes"),
        InlineKeyboardButton("Отмена", callback_data="clear:no"),
    ]])


# ---------- Обработчики ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(HELP_TEXT, reply_markup=MENU)


async def show_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    income = expenses = 0.0
    for item in get_user_transactions(update.effective_user.id):
        if item["type"] == "income":
            income += item["amount"]
        else:
            expenses += item["amount"]

    await update.message.reply_text(
        "Твой баланс:\n\n"
        f"Доходы: +{format_money(income)}\n"
        f"Расходы: -{format_money(expenses)}\n"
        f"Итого: {format_money(income - expenses)}"
    )


async def show_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_transactions = get_user_transactions(update.effective_user.id)
    if not user_transactions:
        await update.message.reply_text("Операций пока нет.")
        return

    lines = ["Последние операции:"]
    for item in reversed(user_transactions[-10:]):
        sign = "+" if item["type"] == "income" else "-"
        lines.append(
            f"{sign}{format_money(item['amount'])} | "
            f"{item['category']} | {item['date']}"
        )

    await update.message.reply_text("\n\n".join(lines))


async def ask_clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Спрашивает подтверждение перед удалением."""
    count = len(get_user_transactions(update.effective_user.id))
    if count == 0:
        await update.message.reply_text("История и так пустая.")
        return

    await update.message.reply_text(
        f"Удалить все операции ({count} шт.)? Это нельзя отменить.",
        reply_markup=confirm_clear_keyboard(),
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Все обычные сообщения: нажатия кнопок меню и ввод суммы."""
    text = update.message.text

    # Любая кнопка меню сбрасывает незаконченную операцию
    if text in MENU_BUTTONS:
        context.user_data.clear()

    if text == BTN_INCOME or text == BTN_EXPENSE:
        context.user_data["type"] = "income" if text == BTN_INCOME else "expense"
        context.user_data["waiting_amount"] = True
        await update.message.reply_text("Введи сумму, например: 150")

    elif text == BTN_BALANCE:
        await show_balance(update, context)

    elif text == BTN_HISTORY:
        await show_history(update, context)

    elif text == BTN_CLEAR:
        await ask_clear(update, context)

    elif context.user_data.get("waiting_amount"):
        amount = parse_amount(text)
        if amount is None:
            await update.message.reply_text(
                "Сумма должна быть положительным числом. Попробуй ещё раз:"
            )
            return

        context.user_data["amount"] = amount
        context.user_data["waiting_amount"] = False
        await update.message.reply_text(
            f"Сумма: {format_money(amount)}\nВыбери категорию:",
            reply_markup=category_keyboard(context.user_data["type"]),
        )

    else:
        await update.message.reply_text("Выбери действие кнопкой внизу.", reply_markup=MENU)


async def category_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Срабатывает при нажатии на кнопку категории."""
    query = update.callback_query
    await query.answer()  # убирает «часики» на кнопке

    op_type = context.user_data.get("type")
    amount = context.user_data.get("amount")
    if op_type is None or amount is None:
        await query.edit_message_text("Что-то пошло не так. Начни заново через меню.")
        return

    category = query.data.split(":", 1)[1]

    transactions = load_transactions()
    transactions.append({
        "user_id": update.effective_user.id,
        "type": op_type,
        "amount": amount,
        "category": category,
        "description": "",
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
    })
    save_transactions(transactions)
    context.user_data.clear()

    name = "Доход" if op_type == "income" else "Расход"
    await query.edit_message_text(
        f"Операция сохранена!\n{name}: {format_money(amount)}\nКатегория: {category}"
    )


async def clear_confirmed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Срабатывает при нажатии «Да, удалить» или «Отмена»."""
    query = update.callback_query
    await query.answer()

    if query.data == "clear:yes":
        deleted = delete_user_transactions(update.effective_user.id)
        await query.edit_message_text(f"Готово, удалено операций: {deleted}.")
    else:
        await query.edit_message_text("Отменено, история осталась на месте.")


def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", start))
    app.add_handler(CallbackQueryHandler(category_chosen, pattern="^cat:"))
    app.add_handler(CallbackQueryHandler(clear_confirmed, pattern="^clear:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    print("Бот запущен. Остановка: Ctrl+C")
    app.run_polling()


if __name__ == "__main__":
    main()

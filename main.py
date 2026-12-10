import json
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

TOKEN = os.getenv("BOT_TOKEN")
DATA_FILE = BASE_DIR / "transactions.json"

if not TOKEN:
    raise ValueError("Не найден BOT_TOKEN. Добавь его в файл .env")


def load_transactions():
    """Загружает операции из JSON-файла."""
    if not DATA_FILE.exists():
        return []

    with open(DATA_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_transactions(transactions):
    """Сохраняет все операции в JSON-файл."""
    with open(DATA_FILE, "w", encoding="utf-8") as file:
        json.dump(transactions, file, ensure_ascii=False, indent=4)


def format_money(amount):
    return f"{amount:.2f} сом"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! Я простой бот для учёта финансов.\n\n"
        "Команды:\n"
        "/income 500 Работа зарплата — добавить доход\n"
        "/expense 150 Еда обед — добавить расход\n"
        "/balance — посмотреть баланс\n"
        "/history — последние операции\n"
        "/help — помощь"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


async def add_income(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await add_operation(update, context, "income")


async def add_expense(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await add_operation(update, context, "expense")


async def add_operation(update, context, operation_type):
    if len(context.args) < 2:
        await update.message.reply_text(
            "Укажи сумму и категорию.\n"
            "Пример: /expense 150 Еда обед"
        )
        return

    try:
        amount = float(context.args[0].replace(",", "."))
        if amount <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("Сумма должна быть положительным числом.")
        return

    category = context.args[1]
    description = " ".join(context.args[2:])

    transactions = load_transactions()
    transactions.append({
        "user_id": update.effective_user.id,
        "type": operation_type,
        "amount": amount,
        "category": category,
        "description": description,
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
    })
    save_transactions(transactions)

    operation_name = "Доход" if operation_type == "income" else "Расход"
    await update.message.reply_text(
        f"Операция сохранена!\n"
        f"{operation_name}: {format_money(amount)}\n"
        f"Категория: {category}"
        + (f"\nОписание: {description}" if description else "")
    )


async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    transactions = load_transactions()
    user_transactions = [
        item for item in transactions
        if item["user_id"] == update.effective_user.id
    ]

    income = sum(
        item["amount"] for item in user_transactions
        if item["type"] == "income"
    )
    expenses = sum(
        item["amount"] for item in user_transactions
        if item["type"] == "expense"
    )

    await update.message.reply_text(
        "Твой баланс:\n\n"
        f"Доходы: +{format_money(income)}\n"
        f"Расходы: -{format_money(expenses)}\n"
        f"Итого: {format_money(income - expenses)}"
    )


async def history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    transactions = load_transactions()
    user_transactions = [
        item for item in transactions
        if item["user_id"] == update.effective_user.id
    ]

    if not user_transactions:
        await update.message.reply_text("Операций пока нет.")
        return

    lines = ["Последние операции:\n"]
    for item in user_transactions[-10:][::-1]:
        sign = "+" if item["type"] == "income" else "-"
        lines.append(
            f"{sign}{format_money(item['amount'])} | "
            f"{item['category']} | {item['date']}"
            + (f"\n{item['description']}" if item["description"] else "")
        )

    await update.message.reply_text("\n\n".join(lines))


def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("income", add_income))
    app.add_handler(CommandHandler("expense", add_expense))
    app.add_handler(CommandHandler("balance", balance))
    app.add_handler(CommandHandler("history", history))

    print("Бот запущен. Остановка: Ctrl+C")
    app.run_polling()


if __name__ == "__main__":
    main()

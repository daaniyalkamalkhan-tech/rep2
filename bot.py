import os
import json
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, LabeledPrice, PreCheckoutQuery
from aiogram.filters import Command
import asyncio

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.environ["BOT_TOKEN"]
#comment
# Your personal Telegram user ID — only this ID can run admin commands.
# Get yours by messaging @userinfobot on Telegram, it'll reply with your ID.
ADMIN_ID = int(os.environ["ADMIN_ID"])

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

DB_PATH = "products.json"

# ---- SIMPLE JSON "DATABASE" ----
# Structure:
# {
#   "portrait1": {
#       "title": "...", "description": "...", "price_stars": 50,
#       "preview_file_id": "...", "full_file_id": "..."
#   }
# }

def load_db():
    if not os.path.exists(DB_PATH):
        return {}
    with open(DB_PATH, "r") as f:
        return json.load(f)


def save_db(data):
    with open(DB_PATH, "w") as f:
        json.dump(data, f, indent=2)


# ---- ADMIN: set a product's preview photo ----
@dp.message(Command("setpreview"))
async def set_preview_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        return  # silently ignore non-admins

    if not message.reply_to_message or not message.reply_to_message.photo:
        await message.answer(
            "Reply to a photo with this command, like:\n"
            "/setpreview portrait1\n"
            "(send the preview photo, then reply to it with this command + product id)"
        )
        return

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: reply to a photo with /setpreview <product_id>")
        return

    product_id = args[1].strip()
    file_id = message.reply_to_message.photo[-1].file_id  # highest resolution

    db = load_db()
    db.setdefault(product_id, {})
    db[product_id]["preview_file_id"] = file_id
    db[product_id].setdefault("title", product_id)
    db[product_id].setdefault("description", "Custom portrait photo.")
    db[product_id].setdefault("price_stars", 50)
    save_db(db)

    await message.answer(f"Preview set for '{product_id}'.")


# ---- ADMIN: set a product's full-res photo ----
@dp.message(Command("setfull"))
async def set_full_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    if not message.reply_to_message or not message.reply_to_message.photo:
        await message.answer("Reply to the full-res photo with /setfull <product_id>")
        return

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: reply to a photo with /setfull <product_id>")
        return

    product_id = args[1].strip()
    file_id = message.reply_to_message.photo[-1].file_id

    db = load_db()
    db.setdefault(product_id, {})
    db[product_id]["full_file_id"] = file_id
    db[product_id].setdefault("title", product_id)
    db[product_id].setdefault("description", "Custom portrait photo.")
    db[product_id].setdefault("price_stars", 50)
    save_db(db)

    await message.answer(f"Full-res photo set for '{product_id}'.")


# ---- ADMIN: set price ----
@dp.message(Command("setprice"))
async def set_price_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    args = message.text.split()
    if len(args) != 3:
        await message.answer("Usage: /setprice <product_id> <stars_amount>")
        return

    product_id, price = args[1], args[2]
    if not price.isdigit():
        await message.answer("Price must be a whole number of Stars.")
        return

    db = load_db()
    db.setdefault(product_id, {})
    db[product_id]["price_stars"] = int(price)
    db[product_id].setdefault("title", product_id)
    db[product_id].setdefault("description", "Custom portrait photo.")
    save_db(db)

    await message.answer(f"Price for '{product_id}' set to {price} Stars.")


# ---- ADMIN: list all products ----
@dp.message(Command("listproducts"))
async def list_products_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    db = load_db()
    if not db:
        await message.answer("No products set up yet.")
        return

    lines = []
    for pid, p in db.items():
        has_preview = "preview_file_id" in p
        has_full = "full_file_id" in p
        lines.append(
            f"{pid}: {p.get('price_stars', '?')} Stars | "
            f"preview={'yes' if has_preview else 'MISSING'} | "
            f"full={'yes' if has_full else 'MISSING'}"
        )
    await message.answer("\n".join(lines))


# ---- CUSTOMER: start ----
@dp.message(Command("start"))
async def start_handler(message: Message):
    await message.answer("Welcome! Send /buy <product_id> to purchase a photo.")


# ---- CUSTOMER: buy ----
@dp.message(Command("buy"))
async def buy_handler(message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: /buy <product_id>\nExample: /buy portrait1")
        return

    product_id = args[1].strip()
    db = load_db()
    product = db.get(product_id)

    if not product or "preview_file_id" not in product or "full_file_id" not in product:
        await message.answer("Sorry, that photo isn't available right now.")
        return

    await message.answer_photo(
        product["preview_file_id"],
        caption="Here's a preview. Pay below to unlock the full-resolution photo.",
    )

    prices = [LabeledPrice(label=product["title"], amount=product["price_stars"])]

    await bot.send_invoice(
        chat_id=message.chat.id,
        title=product["title"],
        description=product["description"],
        payload=product_id,
        provider_token="",  # empty string required for Telegram Stars
        currency="XTR",
        prices=prices,
    )


@dp.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@dp.message(F.successful_payment)
async def successful_payment_handler(message: Message):
    product_id = message.successful_payment.invoice_payload
    db = load_db()
    product = db.get(product_id)

    if not product or "full_file_id" not in product:
        await message.answer("Payment received, but I couldn't find your photo. Contact support.")
        return

    await message.answer_photo(
        product["full_file_id"],
        caption="Payment confirmed! Here's your full-resolution photo.",
    )


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

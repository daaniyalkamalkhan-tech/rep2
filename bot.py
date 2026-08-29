import os
import json
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message,
    LabeledPrice,
    PreCheckoutQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    InputPaidMediaPhoto,
)
from aiogram.filters import Command
import asyncio

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.environ["BOT_TOKEN"]

# Your personal Telegram user ID — only this ID can run admin commands.
# Get yours by messaging @userinfobot on Telegram, it'll reply with your ID.
ADMIN_ID = int(os.environ["ADMIN_ID"])

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

DB_PATH = "/data/products.json"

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


# ---- ADMIN: post NATIVE paid media directly to a channel ----
# This uses Telegram's built-in paid-media system: the photo appears
# blurred in the channel with an "Unlock for X ⭐" button. Payment and
# unlock both happen inside the channel — no bot DM, no separate invoice.
#
# IMPORTANT: Stars from this method are credited to the CHANNEL's balance,
# not the bot's balance. Withdraw them from the channel's own settings.
#
# Usage: send the photo to the bot, then reply to it with:
# /postpaid <channel_username_or_id> <star_count> <description...>
# Example: /postpaid @your_channel 100 Exclusive portrait, full res
@dp.message(Command("postpaid"))
async def post_paid_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    if not message.reply_to_message or not message.reply_to_message.photo:
        await message.answer(
            "Reply to a photo with this command, like:\n"
            "/postpaid @your_channel 100 Exclusive portrait, full res"
        )
        return

    args = message.text.split(maxsplit=3)
    if len(args) < 4:
        await message.answer(
            "Usage: /postpaid <channel> <star_count> <description>\n"
            "Example: /postpaid @your_channel 100 Exclusive portrait, full res"
        )
        return

    channel = args[1].strip()
    star_count_str = args[2].strip()
    description = args[3].strip()

    if not star_count_str.isdigit():
        await message.answer("Star count must be a whole number.")
        return

    star_count = int(star_count_str)
    if not (1 <= star_count <= 25000):
        await message.answer("Star count must be between 1 and 25000.")
        return

    file_id = message.reply_to_message.photo[-1].file_id

    try:
        await bot.send_paid_media(
            chat_id=channel,
            star_count=star_count,
            media=[InputPaidMediaPhoto(media=file_id)],
            caption=description,
        )
        await message.answer(f"Posted paid media to {channel} for {star_count} Stars.")
    except Exception as e:
        await message.answer(
            f"Failed to post: {e}\n\n"
            "Make sure the bot is an admin of that channel with permission to post."
        )


# ---- ADMIN: post a product to a channel with a Buy button ----
# Usage: reply to nothing needed — just run the command with channel + product id.
# Example: /postchannel @your_channel_username portrait1
# The bot must already be added as an admin of that channel with "Post Messages" permission.
@dp.message(Command("postchannel"))
async def post_channel_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    args = message.text.split(maxsplit=2)
    if len(args) < 3:
        await message.answer(
            "Usage: /postchannel <channel_username_or_id> <product_id>\n"
            "Example: /postchannel @your_channel portrait1"
        )
        return

    channel = args[1].strip()
    product_id = args[2].strip()

    db = load_db()
    product = db.get(product_id)

    if not product or "preview_file_id" not in product:
        await message.answer(f"No preview set for '{product_id}'. Set it first with /setpreview.")
        return

    me = await bot.get_me()
    deep_link = f"https://t.me/{me.username}?start={product_id}"

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Buy Now \u2192", url=deep_link)]
        ]
    )

    try:
        await bot.send_photo(
            chat_id=channel,
            photo=product["preview_file_id"],
            caption=f"{product.get('title', product_id)}\n{product.get('price_stars', '?')} Stars",
            reply_markup=keyboard,
        )
        await message.answer(f"Posted '{product_id}' to {channel}.")
    except Exception as e:
        await message.answer(f"Failed to post: {e}\n\nMake sure the bot is an admin of that channel with permission to post.")


# ---- SHARED: send preview + invoice for a given product ----
async def send_product_offer(message: Message, product_id: str):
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


# ---- CUSTOMER: start ----
# Handles both a plain /start, and a deep link like t.me/yourbot?start=portrait1
# which Telegram delivers as the message text "/start portrait1"
@dp.message(Command("start"))
async def start_handler(message: Message):
    args = message.text.split(maxsplit=1)

    if len(args) < 2:
        # Plain /start, no product specified
        await message.answer("Welcome! Send /buy <product_id> to purchase a photo.")
        return

    product_id = args[1].strip()
    await send_product_offer(message, product_id)


# ---- CUSTOMER: buy ----
@dp.message(Command("buy"))
async def buy_handler(message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: /buy <product_id>\nExample: /buy portrait1")
        return

    product_id = args[1].strip()
    await send_product_offer(message, product_id)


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

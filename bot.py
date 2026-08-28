import os
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message,
    LabeledPrice,
    PreCheckoutQuery,
    FSInputFile,
)
from aiogram.filters import Command
import asyncio

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.environ["BOT_TOKEN"]

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ---- CONFIG ----
# Map a simple "product code" to (price in Stars, preview image path, full-res image path)
# For now this is a single hardcoded product. Later this can come from a database.
PRODUCTS = {
    "portrait1": {
        "title": "Portrait Photo",
        "description": "Your custom portrait, full resolution, no watermark.",
        "price_stars": 50,  # 50 Telegram Stars
        "preview_path": "assets/preview_portrait1.jpg",
        "full_path": "assets/full_portrait1.jpg",
    }
}


@dp.message(Command("start"))
async def start_handler(message: Message):
    await message.answer(
        "Welcome! Send /buy to see available photos."
    )


@dp.message(Command("buy"))
async def buy_handler(message: Message):
    product_id = "portrait1"  # single product for now
    product = PRODUCTS[product_id]

    # 1. Send watermarked/low-res preview
    preview = FSInputFile(product["preview_path"])
    await message.answer_photo(
        preview,
        caption="Here's a preview. Pay below to unlock the full-resolution photo.",
    )

    # 2. Send Stars invoice (currency must be XTR, provider_token is empty for Stars)
    prices = [LabeledPrice(label=product["title"], amount=product["price_stars"])]

    await bot.send_invoice(
        chat_id=message.chat.id,
        title=product["title"],
        description=product["description"],
        payload=product_id,  # used to identify which product was bought
        provider_token="",  # empty string required for Telegram Stars
        currency="XTR",
        prices=prices,
    )


@dp.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery):
    # Approve every checkout — add stock/fraud checks here later if needed
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@dp.message(F.successful_payment)
async def successful_payment_handler(message: Message):
    product_id = message.successful_payment.invoice_payload
    product = PRODUCTS.get(product_id)

    if not product:
        await message.answer("Payment received, but I couldn't find your photo. Contact support.")
        return

    full_res = FSInputFile(product["full_path"])
    await message.answer_photo(
        full_res,
        caption="Payment confirmed! Here's your full-resolution photo.",
    )


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

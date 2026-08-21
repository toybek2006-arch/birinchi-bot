import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from aiohttp import web  # <-- RENDER UCHUN KERAK
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("denov_ijara_bot")

# ========================
# ASOSIY SOZLAMALAR
# ========================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

GROUP_INVITE_URL = "https://t.me/+jZPBhnV09W8xODJi"
BOT_RETURN_URL = "https://t.me/denovijara_uylar_bot?start=return"
REQUIRED_GROUP_ID = os.getenv("REQUIRED_GROUP_ID", "").strip()

TELEGRAM_CHANNEL_URL = "https://t.me/maklerdenov"
INSTAGRAM_URL = "https://www.instagram.com/denov_makler/"
YOUTUBE_URL = "https://www.youtube.com/@denov_makler"
MAKLER_PHONE = "+998 94 510 33 32"
MAKLER_URL = "https://wa.me/998945103332"

DELETE_SERVICE_MESSAGES = os.getenv(
    "DELETE_SERVICE_MESSAGES", "true"
).lower() in {"1", "true", "yes", "on"}

REQUIRE_CHECK_BEFORE_WRITING = os.getenv(
    "REQUIRE_CHECK_BEFORE_WRITING", "true"
).lower() in {"1", "true", "yes", "on"}

router = Router()

SUBSCRIBED_STATUSES = {
    ChatMemberStatus.CREATOR,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.MEMBER,
}

WELCOME_TEXT = (
    "🔹 Denov ijara uylar\n"
    "🔹 Uy-joy sohasi reklamalari\n"
    "🔹 Ijara bolimi bizda uchun\n"
    "🔹 Ishonchli va arzon uy-joy topish"
)


def join_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🏠 Guruhga qoshilish",
                    url=GROUP_INVITE_URL,
                )
            ],
            [
                InlineKeyboardButton(
                    text="↩️ Botga qaytish",
                    url=BOT_RETURN_URL,
                )
            ],
            [
                InlineKeyboardButton(
                    text="✅ Men guruhga kirdim — tekshirish",
                    callback_data="check_group_membership",
                )
            ],
        ]
    )


def social_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Telegram kanal", url=TELEGRAM_CHANNEL_URL)],
        [InlineKeyboardButton(text="Instagram", url=INSTAGRAM_URL), InlineKeyboardButton(text="YouTube", url=YOUTUBE_URL)],
        [InlineKeyboardButton(text="Makler bilan boglanish - +998 94 510 33 32", url=MAKLER_URL)],
        [InlineKeyboardButton(text="Qayta tekshirish", callback_data="check_group_membership")]
    ])

def setup_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🏠 Guruhga qoshilish",
                    url=GROUP_INVITE_URL,
                )
            ],
            [
                InlineKeyboardButton(
                    text="✅ Tekshirish",
                    callback_data="check_group_membership",
                )
            ],
        ]
    )


def group_id_is_configured() -> bool:
    return bool(REQUIRED_GROUP_ID)


def is_admin_member(member: object) -> bool:
    return getattr(member, "status", None) in {
        ChatMemberStatus.CREATOR,
        ChatMemberStatus.ADMINISTRATOR,
    }


def open_permissions() -> ChatPermissions:
    return ChatPermissions(
        can_send_messages=True,
        can_send_audios=True,
        can_send_documents=True,
        can_send_photos=True,
        can_send_videos=True,
        can_send_video_notes=True,
        can_send_voice_notes=True,
        can_send_polls=True,
        can_send_other_messages=True,
        can_add_web_page_previews=True,
        can_invite_users=True,
        can_manage_topics=True,
    )


async def is_group_member(bot: Bot, user_id: int) -> bool:
    if not group_id_is_configured():
        return False

    try:
        member = await bot.get_chat_member(
            chat_id=REQUIRED_GROUP_ID,
            user_id=user_id,
        )
    except Exception as error:
        logger.warning("Guruh azoligini tekshirishda xato: %s", error)
        return False

    if member.status in SUBSCRIBED_STATUSES:
        return True

    return (
        member.status == ChatMemberStatus.RESTRICTED
        and bool(getattr(member, "is_member", False))
    )


async def restrict_new_member(bot: Bot, chat_id: int, user_id: int) -> None:
    if not REQUIRE_CHECK_BEFORE_WRITING:
        return
    try:
        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            permissions=ChatPermissions(can_send_messages=False),
        )
    except Exception as error:
        logger.warning("Yangi azoni cheklab bolmadi: %s", error)


async def allow_member_to_write(bot: Bot, user_id: int) -> None:
    if not REQUIRE_CHECK_BEFORE_WRITING:
        return
    try:
        await bot.restrict_chat_member(
            chat_id=REQUIRED_GROUP_ID,
            user_id=user_id,
            permissions=open_permissions(),
        )
    except Exception as error:
        logger.warning("Azoga yozish huquqini ochib bolmadi: %s", error)


async def safe_delete(message: Message) -> None:
    try:
        await message.delete()
    except Exception as error:
        logger.warning(
            "Xizmat xabarini ochirib bolmadi: chat=%s message=%s error=%s",
            message.chat.id,
            message.message_id,
            error,
        )


async def send_approved_content(bot: Bot, chat_id: int) -> None:
    text = (
        "✅ Guruhga obuna tasdiqlandi!\n\n"
        "Yangiliklar va elonlardan xabardor bolib turing.\n\n"
        f"{WELCOME_TEXT}\n\n"
        "📲 Bizni ijtimoiy tarmoqlarda kuzatib boring:"
    )
    await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=social_keyboard(),
    )


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def start_handler(message: Message, bot: Bot) -> None:
    if not group_id_is_configured():
        await message.answer(
            "Bot hali tuliq sozlanmagan. Administrator guruh ID sini .env fayliga kiritishi kerak.",
            reply_markup=setup_keyboard(),
        )
        return

    if await is_group_member(bot, message.from_user.id):
        await send_approved_content(bot, message.chat.id)
        return

    await message.answer(
        "Assalomu alaykum! 🏡 Denov ijara uylar botiga xush kelibsiz.\n\n"
        "Yangiliklar va elonlarni olish uchun avval guruhga qoshiling.\n"
        "Guruhga kirgach, botga qayting va tekshirish tugmasini bosing.",
        reply_markup=join_keyboard(),
    )


@router.callback_query(F.data == "check_group_membership")
async def check_membership_handler(callback: CallbackQuery, bot: Bot) -> None:
    if not group_id_is_configured():
        await callback.answer(
            "Bot hali guruh ID si bilan sozlanmagan.",
            show_alert=True,
        )
        return

    if await is_group_member(bot, callback.from_user.id):
        await allow_member_to_write(bot, callback.from_user.id)
        await callback.answer("✅ Obuna tasdiqlandi!")
        if callback.message:
            try:
                await callback.message.edit_text(
                    "✅ Obuna tasdiqlandi! Malumotlar tayyorlanmoqda..."
                )
            except Exception:
                pass
        await send_approved_content(bot, callback.from_user.id)
    else:
        await callback.answer(
            "Avval guruhga kiring, keyin shu tugmani yana bosing.",
            show_alert=True,
        )


@router.message(Command("check"), F.chat.type == ChatType.PRIVATE)
async def check_command_handler(message: Message, bot: Bot) -> None:
    if await is_group_member(bot, message.from_user.id):
        await allow_member_to_write(bot, message.from_user.id)
        await send_approved_content(bot, message.chat.id)
    else:
        await message.answer(
            "Siz hali guruhga azo bolmagansiz.",
            reply_markup=join_keyboard(),
        )


@router.message(Command("id"))
async def chat_id_handler(message: Message) -> None:
    await message.answer(
        f"Bu chat ID: `{message.chat.id}`",
        parse_mode="Markdown",
    )


@router.message(F.new_chat_members)
async def new_member_service_handler(message: Message, bot: Bot) -> None:
    if DELETE_SERVICE_MESSAGES:
        await safe_delete(message)

    if not REQUIRE_CHECK_BEFORE_WRITING:
        return
    if not REQUIRED_GROUP_ID or str(message.chat.id) != REQUIRED_GROUP_ID:
        return

    for member in message.new_chat_members or []:
        if member.is_bot:
            continue
        try:
            current = await bot.get_chat_member(
                chat_id=message.chat.id,
                user_id=member.id,
            )
            if is_admin_member(current):
                continue
        except Exception as error:
            logger.warning("Yangi azoni tekshirishda xato: %s", error)
            continue
        await restrict_new_member(bot, message.chat.id, member.id)


@router.message(F.left_chat_member)
async def left_member_service_handler(message: Message) -> None:
    if DELETE_SERVICE_MESSAGES:
        await safe_delete(message)


# ========================
# RENDER UCHUN WEB SERVER
# ========================
async def handle_ping(request):
    return web.Response(text="Bot ishlayapti ✅")


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN .env faylida korsatilmagan")

    bot = Bot(token=BOT_TOKEN)
    dispatcher = Dispatcher()
    dispatcher.include_router(router)

    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Botni boshlash"),
            BotCommand(command="check", description="Azolikni tekshirish"),
            BotCommand(command="id", description="Chat ID ni korsatish"),
        ]
    )

    logger.info("Bot ishga tushdi")
    
    # Render uchun kichik veb-serverni ishga tushiramiz
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    
    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    try:
        await dispatcher.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

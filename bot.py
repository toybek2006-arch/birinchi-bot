import asyncio
import logging
import os
import sqlite3
from datetime import datetime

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
# DATABASE FUNCTIONS
# ========================
DB_NAME = "foydalanuvchilar.db"

def initialize_database():
    """
    Ma'lumotlar bazasiga ulanadi va agar jadval mavjud bo'lmasa, uni yaratadi.
    """
    try:
        connection = sqlite3.connect(DB_NAME)
        cursor = connection.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                username TEXT,
                full_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        ''')
        
        connection.commit()
        connection.close()
        logger.info("Ma'lumotlar bazasi muvaffaqiyatli sozlandi.")
    except sqlite3.Error as e:
        logger.error(f"Baza bilan ishlashda xatolik yuz berdi: {e}")

def save_user(telegram_id, username, full_name):
    """
    Foydalanuvchi bazada bo'lmasa qo'shadi, bo'lsa ma'lumotlarini yangilaydi.
    """
    try:
        connection = sqlite3.connect(DB_NAME)
        cursor = connection.cursor()
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        cursor.execute('''
            INSERT INTO users (telegram_id, username, full_name, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name
        ''', (telegram_id, username, full_name, current_time))
        
        connection.commit()
        connection.close()
    except sqlite3.Error as e:
        logger.error(f"Foydalanuvchini saqlashda xatolik: {e}")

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
MAKLER_URL = "https://t.me/makler_aloqa"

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

# ========================
# KEYBOARDS CONFIGURATION
# ========================
def join_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🏠 Guruhga qo'shilish",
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
                    text="✅ Obunani tekshirish",
                    callback_data="check_group_membership",
                )
            ],
        ]
    )

def social_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Telegram Kanalimiz", url=TELEGRAM_CHANNEL_URL)],
        [InlineKeyboardButton(text="📸 Instagram", url=INSTAGRAM_URL), InlineKeyboardButton(text="▶️ YouTube", url=YOUTUBE_URL)],
        [InlineKeyboardButton(text="📞 Makler bilan bog'lanish", url=MAKLER_URL)],
        [InlineKeyboardButton(text="🔄 Qayta tekshirish", callback_data="check_group_membership")]
    ])

def setup_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🏠 Guruhga qo'shilish",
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
        logger.warning("Guruh a'zoligini tekshirishda xato: %s", error)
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
        logger.warning("Yangi a'zoni cheklab bo'lmadi: %s", error)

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
        logger.warning("A'zoga yozish huquqini ochib bo'lmadi: %s", error)

async def safe_delete(message: Message) -> None:
    try:
        await message.delete()
    except Exception as error:
        logger.warning(
            "Xizmat xabarini o'chirib bo'lmadi: chat=%s message=%s error=%s",
            message.chat.id,
            message.message_id,
            error,
        )

# ========================
# APPROVED CONTENT & TEXTS
# ========================
async def send_approved_content(message_or_callback, bot: Bot, chat_id: int, edit_mode: bool = False) -> None:
    success_text = (
        "✅ **Tabriklaymiz, a'zoligingiz muvaffaqiyatli tasdiqlandi!**\n\n"
        "«**Denov Ijara Uylar**» rasmiy platformasiga xush kelibsiz. Biz sizga Denov shahri bo'ylab eng sara, arzon va xavfsiz uy-joylarni topishda ko'maklashamiz.\n\n"
        "🌐 **Bizning rasmiy axborot manbalarimiz:**\n"
        "• 📢 [Telegram Kanalimiz](https://t.me/maklerdenov) — *Kunlik yangi va qaynoq e'lonlar oqimi.*\n"
        "• 📸 [Instagram Sahifamiz](https://www.instagram.com/denov_makler/) — *Uylarning video-obzorlari va interyerlar.*\n"
        "• ▶️ [YouTube Kanalimiz](https://www.youtube.com/@denov_makler) — *Uy tanlash bo'yicha foydali videolar.*\n\n"
        "📞 **Tezkor bog'lanish va buyurtmalar:**\n"
        "• [Makler bilan to'g'ridan-to'g'ri bog'lanish](https://t.me/makler_aloqa) (Tel: +998 94 510 33 32)"
    )
    
    if edit_mode and hasattr(message_or_callback, "edit_text"):
        try:
            await message_or_callback.edit_text(
                success_text,
                reply_markup=social_keyboard(),
                parse_mode="Markdown",
                disable_web_page_preview=True
            )
            return
        except Exception:
            pass

    await bot.send_message(
        chat_id=chat_id,
        text=success_text,
        reply_markup=social_keyboard(),
        parse_mode="Markdown",
        disable_web_page_preview=True,
    )

# ========================
# ROUTERS & HANDLERS
# ========================
@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def start_handler(message: Message, bot: Bot) -> None:
    user = message.from_user
    # Bazaga foydalanuvchini saqlash (SQL database integration)
    save_user(user.id, user.username, user.full_name)
    logger.info(f"Foydalanuvchi bazaga yozildi: {user.id} ({user.full_name})")

    if not group_id_is_configured():
        await message.answer(
            "Bot hali to'liq sozlanmagan. Administrator guruh ID sini .env fayliga kiritishi kerak.",
            reply_markup=setup_keyboard(),
        )
        return

    if await is_group_member(bot, user.id):
        await send_approved_content(message, bot, message.chat.id, edit_mode=False)
        return

    # 1-variantdagi obuna talab qiluvchi salomlashish matni
    welcome_text = (
        f"Assalomu alaykum, **{user.full_name}**! 🏡\n\n"
        f"«**Denov Ijara Uylar**» rasmiy axborot markaziga xush kelibsiz. Biz sizga Denov shahri bo'ylab eng sara, xavfsiz va hamyonbop uy-joylarni topishda yaqindan ko'maklashamiz.\n\n"
        f"⚠️ *Botning barcha imkoniyatlari, kunlik e'lonlar va qaynoq variantlardan foydalanish uchun avval rasmiy guruhimizga a'zo bo'lishingiz kerak.*\n\n"
        f"👇 *Iltimos, davom etish uchun quyidagi tugmani bosing:*"
    )
    await message.answer(welcome_text, reply_markup=join_keyboard(), parse_mode="Markdown")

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
        # Edit text orqali chatni to'ldirib yubormasdan yangilash
        await send_approved_content(callback.message, bot, callback.from_user.id, edit_mode=True)
    else:
        await callback.answer(
            "❌ Siz hali guruhga to'liq qo'shilmadingiz yoki tekshiruvdan o'ta olmadingiz. Iltimos, avval guruhga a'zo bo'ling!",
            show_alert=True,
        )

@router.message(Command("check"), F.chat.type == ChatType.PRIVATE)
async def check_command_handler(message: Message, bot: Bot) -> None:
    if await is_group_member(bot, message.from_user.id):
        await allow_member_to_write(bot, message.from_user.id)
        await send_approved_content(message, bot, message.chat.id, edit_mode=False)
    else:
        await message.answer(
            "Siz hali guruhga a'zo bo'lmagansiz.",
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
            logger.warning("Yangi a'zoni tekshirishda xato: %s", error)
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
        raise RuntimeError("BOT_TOKEN .env faylida ko'rsatilmagan")

    # Bot ishga tushganda ma'lumotlar bazasini yaratish
    initialize_database()

    bot = Bot(token=BOT_TOKEN)
    dispatcher = Dispatcher()
    dispatcher.include_router(router)

    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Botni boshlash"),
            BotCommand(command="check", description="A'zolikni tekshirish"),
            BotCommand(command="id", description="Chat ID ni ko'rsatish"),
        ]
    )

    logger.info("Denov Ijara Boti muvaffaqiyatli ishga tushdi.")
    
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

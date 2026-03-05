import asyncio
import logging
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

# ТВОЙ ТОКЕН БОТА (получи у @BotFather)
BOT_TOKEN = "8787248004:AAEUvAOivAXyQoEN2Zl0B3nO2HI3itEVqEk"
CHAT_ID = "683008058"  # Твой Telegram ID (узнай через @userinfobot)

# БАЗОВАЯ ДАТА (от неё отсчитываются 3 периода)
BASE_DATE = datetime.now().strftime("%d-%m-%Y") 

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

notified_slots = set()

# Функция для форматирования даты в ДД-ММ-ГГГГ
def format_date_for_url(date_str):
    dt = datetime.strptime(date_str, "%d-%m-%Y")
    return date_str  # Уже в правильном формате

# Генерация трех дат: базовая, +1 неделя, +2 недели
def get_three_dates(base_date_str):
    base_date = datetime.strptime(base_date_str, "%d-%m-%Y")
    
    dates = [
        base_date.strftime("%d-%m-%Y"),                           # Текущая (базовая)
        (base_date + timedelta(weeks=1)).strftime("%d-%m-%Y"),    # +1 неделя
        (base_date + timedelta(weeks=2)).strftime("%d-%m-%Y")     # +2 недели
    ]
    return dates

# Парсер для одной конкретной даты
def parse_dentist_schedule_for_date(target_date):
    url = f"https://medinfo-yar.ru/index.php/shed?lu_num=458&shed_dt={target_date}&spec_num=&fio=&sort=1"
    
    try:
        response = requests.get(url)
        response.encoding = "windows-1251"
        soup = BeautifulSoup(response.text, "html.parser")
        
        table = soup.find('table', {'bgcolor': '#c0c0e0'})
        dates = []
        
        if table:
            date_cells = table.find_all('td', class_='tdH')
            for cell in date_cells:
                cell_text = cell.get_text(strip=True)
                if '-' in cell_text and len(cell_text) == 10:
                    dates.append(cell_text)
        
        surgeon_cells = soup.find_all('td', string='Зубной врач')
        available_slots = []
        
        for surgeon_cell in surgeon_cells:
            row = surgeon_cell.find_parent('tr')
            doctor_cells = row.find_all('td', class_='tdO')
            doctor_name = doctor_cells[0].get_text(strip=True) if doctor_cells else "Имя неизвестно"
            
            schedule_cells = row.find_all('td', class_='tdShed_2')
            
            for i, cell in enumerate(schedule_cells):
                span = cell.find('span')
                if span and i < len(dates):
                    style = span.get('style', '')
                    slots_text = span.get_text(strip=True)
                    
                    if 'ffd000' in style.lower() and slots_text.isdigit() and int(slots_text) > 0:
                        link = cell.find('a', class_='tdShed_2_sel')
                        if link:
                            for sp in link.find_all('span', recursive=False):
                                sp.decompose()
                            time_slot = link.get_text(separator=' ', strip=True)
                            
                            available_slots.append({
                                'doctor': doctor_name,
                                'date': dates[i],
                                'time': time_slot,
                                'slots': slots_text,
                                'period': target_date  # Какая дата проверялась
                            })
        return available_slots
        
    except Exception as e:
        logger.error(f"Ошибка парсинга для {target_date}: {e}")
        return []

# Главная функция проверки всех трех периодов
async def check_schedule():
    global notified_slots
    
    # Получаем три даты
    check_dates = get_three_dates(BASE_DATE)
    
    all_slots = []
    
    # Парсим каждую дату
    for date in check_dates:
        logger.info(f"Проверяю дату: {date}")
        slots = parse_dentist_schedule_for_date(date)
        all_slots.extend(slots)
    
    # Фильтруем новые слоты
    new_slots = []
    for slot in all_slots:
        slot_key = f"{slot['doctor']}_{slot['date']}_{slot['time']}"
        
        if slot_key not in notified_slots:
            new_slots.append(slot)
            notified_slots.add(slot_key)
    
    # Отправляем уведомления
    for slot in new_slots:
        period_names = {
            BASE_DATE: "ближайшие дни",
            get_three_dates(BASE_DATE)[1]: "через неделю", 
            get_three_dates(BASE_DATE)[2]: "через 2 недели"
        }
        period = period_names.get(slot['period'], "неизвестный период")
        
        message = f"""🔥 Свободная запись к стоматологу! 🔥

👨‍⚕️ Врач: {slot['doctor']}
📅 Дата: {slot['date']}
🕒 Время: {slot['time']}
🎟️ Свободно слотов: {slot['slots']}
📊 Период: {period}"""

        try:
            await bot.send_message(CHAT_ID, message)
            logger.info(f"Уведомление: {slot['doctor']} - {slot['time']} ({period})")
        except Exception as e:
            logger.error(f"Ошибка отправки: {e}")

# Inline клавиатура
def get_main_keyboard():
    dates = get_three_dates(BASE_DATE)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑️ Очистить историю", callback_data="clear_slots")],
    ])
    return keyboard

# Команды остаются прежними с небольшими изменениями
@dp.message(Command("start"))
async def start_command(message):
    dates = get_three_dates(BASE_DATE)
    await message.answer(
        f"👋 Бот запущен!\n\n"
        f"📅 Проверяю периоды:\n"
        f"• {dates[0]} (сегодня)\n"
        f"• {dates[1]} (+1 неделя)\n"
        f"• {dates[2]} (+2 недели)\n\n"
        f"📊 История слотов: {len(notified_slots)}\n"
        "✅ Проверка каждую минуту!",
        reply_markup=get_main_keyboard()
    )

@dp.callback_query(lambda c: c.data == "clear_slots")
async def clear_slots_callback(callback):
    global notified_slots
    old_count = len(notified_slots)
    notified_slots.clear()
    
    dates = get_three_dates(BASE_DATE)
    await callback.message.edit_text(
        f"✅ История очищена!\n"
        f"🗑️ Удалено: {old_count} записей\n\n"
        f"📅 Теперь проверяю:\n"
        f"• {dates[0]}\n• {dates[1]}\n• {dates[2]}\n\n"
        "🔄 Мониторинг продолжается...",
        reply_markup=get_main_keyboard()
    )

@dp.callback_query(lambda c: c.data == "show_dates")
async def show_dates_callback(callback):
    dates = get_three_dates(BASE_DATE)
    await callback.answer(f"Проверяемые даты:\n• {dates[0]}\n• {dates[1]}\n• {dates[2]}", show_alert=True)

@dp.message(Command("status"))
async def status_command(message):
    dates = get_three_dates(BASE_DATE)
    await message.answer(
        f"✅ Бот работает!\n"
        f"📅 Периоды: {dates[0]} | {dates[1]} | {dates[2]}\n"
        f"📊 Слотов в истории: {len(notified_slots)}\n"
        f"⏰ Проверка каждую минуту!",
        reply_markup=get_main_keyboard()
    )

# Команда смены базовой даты
@dp.message(Command("date"))
async def date_command(message):
    global BASE_DATE
    try:
        args = message.text.split()
        if len(args) < 2:
            await message.answer(
                "❌ Укажите базовую дату (ДД-ММ-ГГГГ)\n"
                "Пример: /date 19-03-2026\n\n"
                "Будут проверяться: базовая +1неделя +2недели",
                reply_markup=get_main_keyboard()
            )
            return
        
        new_base_date = args[1].strip()
        if len(new_base_date) == 10 and new_base_date.count('-') == 2:
            BASE_DATE = new_base_date
            dates = get_three_dates(BASE_DATE)
            await message.answer(
                f"✅ Базовая дата: {BASE_DATE}\n"
                f"📅 Проверяю:\n"
                f"• {dates[0]}\n• {dates[1]}\n• {dates[2]}\n"
                f"📊 История: {len(notified_slots)}",
                reply_markup=get_main_keyboard()
            )
            logger.info(f"Базовая дата изменена: {BASE_DATE}")
        else:
            await message.answer("❌ Формат: ДД-ММ-ГГГГ", reply_markup=get_main_keyboard())
    except:
        await message.answer("❌ Ошибка установки даты!", reply_markup=get_main_keyboard())

async def main():
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_schedule, IntervalTrigger(minutes=1), id='dentist_check')
    scheduler.start()
    
    dates = get_three_dates(BASE_DATE)
    logger.info(f"🚀 Бот запущен! Периоды: {dates}")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
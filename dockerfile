# Используем официальный образ Python
FROM python:3.11-slim

# Устанавливаем рабочую директорию
WORKDIR /app

# Копируем файлы приложения
COPY dentist_bot.py /app/dentist_bot.py
COPY requirements.txt /app/requirements.txt

# Устанавливаем зависимости
RUN pip install --no-cache-dir -r requirements.txt

# Указываем переменные окружения для корректной работы
ENV PYTHONUNBUFFERED=1

# Запускаем приложение
CMD ["python", "dentist_bot.py"]

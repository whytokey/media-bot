# Берем легкую версию Python
FROM python:3.10-slim

# Устанавливаем ffmpeg, он часто нужен парсерам (yt-dlp) для склейки видео и звука
RUN apt-get update && apt-get install -y ffmpeg && rm -rf /var/lib/apt/lists/*

# Создаем рабочую папку внутри контейнера
WORKDIR /app

# Сначала копируем список зависимостей и устанавливаем их
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем сам скрипт бота
COPY . .

# Команда для старта
CMD ["python", "bot.py"]
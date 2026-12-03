# DMED test bot (Telegram + Mini App)

Как работает:
1. `/start` → бот предлагает выбрать количество вопросов (10 / 20 / 30 / 50 / все 96).
2. Появляется кнопка **«▶️ Testni boshlash»** — она открывает Mini App с тестом.
3. В конце в Mini App показывается результат; кнопка **«Natijani botga yuborish»** отправляет его в бот.
4. Бот присылает счёт и список неправильных ответов (ваш ответ + правильный).

## Структура
- `webapp/index.html` — Mini App (статическая страница, без сервера)
- `webapp/questions.json` — 96 вопросов (первый ответ всегда правильный, в тесте варианты перемешиваются)
- `bot.py` — бот на aiogram 3 (long polling)
- `tools/extract_questions.py` — пересоздаёт `questions.json` из исходного HTML

## 1. Разместить Mini App (нужен HTTPS)
Проще всего — GitHub Pages:
1. Залить проект в GitHub‑репозиторий.
2. Settings → Pages → Source: *Deploy from a branch*, ветка `main`, папка `/ (root)`.
3. Mini App будет по адресу `https://<user>.github.io/<repo>/webapp/index.html`.

Подойдёт любой статический хостинг (Netlify, Vercel, Cloudflare Pages) — нужна только папка `webapp`.

## 2. Запустить бота
```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # вписать BOT_TOKEN и WEBAPP_URL
.venv\Scripts\python bot.py
```
`WEBAPP_URL` — адрес **папки** `webapp` без слеша в конце, например `https://user.github.io/dmed_help_bot/webapp`.

## Обновить вопросы
```bash
python tools/extract_questions.py "путь/к/dmed-test.html"
```
После этого перезалить `webapp/questions.json` на хостинг и перезапустить бота
(бот и Mini App должны использовать одинаковый файл — бот ищет вопросы по индексу).

## Примечание
Результат передаётся через `Telegram.WebApp.sendData`, который работает только когда Mini App
открыт кнопкой из reply‑клавиатуры (так и сделано). Поэтому отдельный backend не нужен.

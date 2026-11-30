# Yuvgo — статистика

Дашборд по Yuvgo: пользователи, тарифы, самомойки, платёжки, партнёры. Выбор периода: пресеты, месяцы, свои даты.

- Сайт: GitHub Pages (ветка `main`, корень).
- Данные: `data/*.csv` — только агрегаты, без имён и телефонов.
- Обновление: `.github/workflows/update-data.yml`, каждый день в 06:15 по Ташкенту, либо вручную (Actions → Update data → Run workflow).

## Секреты репозитория
Settings → Secrets and variables → Actions → New repository secret:
- `YUVGO_EMAIL` — email read-only админа
- `YUVGO_PASSWORD` — его пароль

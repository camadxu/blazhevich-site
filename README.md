# Blazhevich — сайт о Владиславе Блажевиче

Статический сайт о тромбонисте и педагоге Владиславе Михайловиче Блажевиче (1881–1942).
Многостраничный: русская и английская версии. Сборка — Python 3 (только стандартная библиотека), база данных и Node.js не нужны.
PHP нужен для PDF «Трудов» (`src/access.php`, код из письма) и независимой закрытой
библиотеки `/library/` (`src/library/index.php`, `docs/LIBRARY.md`). Не публиковать на статическом сервере без PHP.

Адрес сайта: **https://blazhevich.tech**. Тест: **https://test.blazhevich.tech**.

## Структура

```
blazhevich-site/
├── build.py             сборщик (только стандартная библиотека Python 3)
├── enhancements.py      пост-обработка сборки (перенос 404, служебные правки)
├── 404.html             страница 404 (входит в сборку)
├── maintenance.html     заглушка «сайт временно закрыт» для режима 503
├── AGENTS.md            правила для ИИ-агентов: читать перед любой правкой
├── README.md            этот файл
├── src/                 исходники страниц и стилей
│   ├── style.css        все стили сайта
│   ├── script.js        весь скрипт сайта
│   ├── ru/*.html        русские страницы: hero, biography, works, listen, schools, about,
│   │                    досье moscow, leningrad, us-schools
│   └── en/*.html        английские: page.html (каркас витрин), досье moscow, leningrad, us-schools
├── assets/              изображения, шрифты (woff2), fonts.css, og-*.jpg
├── data/                реестр трудов works.json и «Полка» shelf.json (схема — works.md); выпуски «Ленты» data/news/;
│                        пожертвования donate.json и услуги services.json (схема — support.md)
├── files/               исходные PDF из реестра, не каталог для прямой публикации
├── wallet_address.py    проверка публичных адресов кошельков для страницы пожертвований
├── tools/               проверки (check_site, test_v3, test_maintenance), генераторы
│                        изображений (scenes/, media/, photo_tone), QR-кодов (make_donate_qr.py), news_agent.py
├── docs/                документация и исследования: DEPLOY, PLAN, LIBRARY, TROMBONIST-PHOTOS,
│                        docs/research/ — ресёрши (Ленинград, «Блажевич в мире», источники ленты)
├── .deploy/htaccess     шаблон .htaccess для деплой-веток (404, 503-режим, 301, кэш, заголовки)
├── .github/             workflows (deploy-test — авто на push в main; deploy-prod — вручную)
│                        и scripts/publish-artifact.sh
└── site/                результат сборки (в репозитории не хранится)
```

Страницы: `index.html` — витрина (первый экран, вступление, биография полосой,
полоса «Школа и традиция», лента);
`works.html`, `listen.html`, `schools.html`, `about.html` — разделы;
`moscow.html`, `leningrad.html`, `us-schools.html` — досье «Школа и традиция»;
`support.html` («Поддержать проект»: пожертвования криптовалютой) и `services.html` («Оркестровка по заказу»)
— страницы из данных, в меню не входят, вход с «О проекте», подвала и «Трудов».
Английские зеркала — `en/…`. Старые адреса (`scores.html`, `concertos.html`, `usa.html`,
`biography.html`, а также `en/scores`, `en/concertos`, `en/usa`) — переадресации.

## Сборка

Из корня репозитория, где лежит `build.py`:

```bash
python3 build.py --release --domain https://blazhevich.tech --lastmod ГГГГ-ММ-ДД   # публичная
python3 build.py                                                                   # черновик: noindex + плашка
```

Проверки после сборки (все обязаны пройти):

```bash
python3 tools/check_site.py
python3 tools/test_v3.py      # с теми же --release/--domain/--lastmod или через BLZ_DOMAIN/BLZ_LASTMOD
python3 tools/test_maintenance.py
python3 tools/test_score_access.py  # PHP_BIN или php в PATH; письма перехватываются локально
```

Сборка детерминированна: повторный запуск с теми же аргументами даёт байт-в-байт тот же
результат (в том числе на Windows — сборщик принудительно пишет LF). `--lastmod` — дата
содержательной редакции, не механическая дата.

Генераторы изображений (`tools/scenes/*_scene.py`, `tools/media/make_og.py`,
`tools/photo_tone.py`) для сборки не нужны: нужны Pillow/numpy, запускаются вручную,
результат коммитится в `assets/`.

## Деплой

CI сам собирает и проверяет сайт: push в `main` публикует ветку `deploy/test`
(черновая сборка для test.blazhevich.tech), прод `deploy/prod` — только ручной
workflow «ПРОДАКШЕН», который запускает владелец или агент по его прямой команде. Хостинг забирает артефакт-ветки
сам по read-only deploy-ключу. Порядок подключения GitHub + Hostinger: `docs/DEPLOY.md`.
Правила работы для агентов, запреты и история решений: `AGENTS.md`.

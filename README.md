# Liberal Gram

Telegram-казино на gram: краш, кости, мины, футбол ⚽, куб 🎲. Работает в личке и в групповых чатах.

## Структура
```
app/
  main.py            точка входа:  python -m app.main
  core/              config, db, ledger (баланс), settings (админ-настройки), fair (provably fair)
  games/             чистая математика игр (crash, dice, mines)
  bot/               handlers/ (menu, games, chat, wallet, promo, admin), keyboards, banner
  payments/          CryptoBot, xRocket, poller (автозачисление)
assets/              шрифты и брендинг (аватар, баннер)
tests/               тесты математики и честности
tools/make_brand.py  перегенерация картинок
```

## Запуск
```bash
cp .env.example .env        # заполнить BOT_TOKEN и ADMIN_IDS (остальное по желанию)
docker compose up -d --build
docker compose logs -f bot
```
Без Docker: `pip install -r requirements.txt && python -m app.main` (нужен PostgreSQL, `DATABASE_URL`).

## GitHub
```bash
git init && git add . && git commit -m "init"
git branch -M main
git remote add origin https://github.com/<you>/liberal-gram.git
git push -u origin main
```
`.env` в `.gitignore`, токены в репозиторий не попадают. CI (`.github/workflows/ci.yml`) гоняет тесты на каждый push.

## Настройка бота (@BotFather)
- `/setprivacy` → Disable (чтобы бот видел «краш 1», «профиль» без слеша в группах)
- `/setuserpic` → `assets/brand/avatar.png`, `/setdescriptionpic` → `assets/brand/banner.png`
- Команды подставляются автоматически при старте.

## Игра в чатах
`/dice 1 м|б`, `/crash 1`, `/mines 1 3`, `/profile`, `/balance`, `/top`, `/promo КОД`, `/referral`, `/commands`.
Можно без слеша: «краш 1», «кости 1 б», «мины 1 5», «профиль», «баланс», «топ».
Пополнение и вывод — только в личке. Кнопки игр работают только у владельца игры.

## Админка (`/admin`, только `ADMIN_IDS`)
Статистика и доход; настройки на лету (реф-бонусы, режим начисления, мин. вывод/пополнение,
мин./макс. ставка, комиссия до 10%); поиск пользователя по ID/@username с логами; промокоды;
заявки на вывод (платишь сам, жмёшь «Выплачено») и на пополнение через лавешку.

### Демо-режим (только админы)
`/demo` — включить/выключить, `/demo 500` — включить с балансом 500. Игры идут на виртуальный баланс,
реальные деньги, транзакции и статистика не затрагиваются. Обычным игрокам команда недоступна.

## Пополнение по курсу gram
- ⭐ Telegram Stars: игрок вводит число звёзд, бот выставляет счёт (XTR), зачисляет `звёзды × курс`. Курс фиксируется в момент выставления счёта.
- ₽ Рубли через поддержку: игрок пишет админу (`SUPPORT_USERNAME`), платит ему; админ в `/admin → 💰 Выдать баланс`
  (или `/give @user 500 руб`, `/give @user 50 ⭐`, `/give @user 3`) вводит сумму, бот переводит по курсу и зачисляет. `/take` списывает.
- Курсы (`STAR_RATE`, `RUB_PER_GRAM`) меняются в `/admin → Настройки`.

## Отыгрыш перед выводом
Пополнения, промокоды и реф-бонусы нужно отыграть ставками в x`WAGER_MULT` (по умолчанию 1.7), только потом работает вывод.
Выигрыши отыгрыша не добавляют. Остаток виден в профиле, множитель меняется в `/admin → Настройки` (0 = выключить).

## Платежи
- Пополнение: @CryptoBot, @xRocket и @laveshka (Lave Pay API) с автозачислением. Без `LAVEPAY_API_KEY` лавэшка работает вручную (скриншот + подтверждение админом).
- xRocket: JWT-токен (eyJ...) → новый Pay API, обычный токен → старый. Зависшие платежи (>10 мин) админ зачисляет вручную: /admin → Заявки.
- Вывод: заявка, выплата вручную. Минимум по умолчанию 2 gram.
- `CURRENCY=gram`, `GRAM_RATE` — сколько gram за 1 USDT при пополнении.

## Честность
HMAC-SHA256(server_seed, client_seed:nonce), хеш сида виден заранее, `/newseed` раскрывает старый.
Комиссия `HOUSE_EDGE` (по умолчанию 5%), тесты проверяют RTP.

## Важно
Онлайн-казино требует лицензии, в ряде стран (в т.ч. РФ) это незаконно. 18+.

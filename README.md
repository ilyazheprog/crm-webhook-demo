# Website → CRM · повторная доставка заявок

[![CI](https://github.com/ilyazheprog/crm-webhook-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/ilyazheprog/crm-webhook-demo/actions/workflows/ci.yml)

A local Python example of a website posting full lead snapshots to a small CRM over HTTP. SQLite keeps a single deal per lead. Duplicate deliveries and stale updates cannot roll back a newer snapshot.

Как отправить форму с сайта в CRM, если запрос может прийти дважды или с опозданием? В примере есть отправитель, локальный HTTP-приёмник и две таблицы SQLite. [Интерактивная версия в браузере](https://ilyazheprog.com/api-integration#demo) позволяет попробовать повтор вручную.

## Запуск

Python 3.10+ со стандартной библиотекой и SQLite 3.24+. Все примеры используют вымышленные данные.

```sh
git clone https://github.com/ilyazheprog/crm-webhook-demo.git
cd crm-webhook-demo
python3 demo.py
python3 -m unittest -v
```

Демо запускает HTTP-сервер на свободном порту 127.0.0.1, выполняет пять запросов, выводит JSON и закрывает временную базу. Доступ к внешним системам и токены не требуются.

| Доставка | Версия | Результат | Статус сделки |
| --- | ---: | --- | --- |
| evt-1 | 1 | created | new |
| evt-1 повторно | 1 | duplicate | new |
| evt-2 | 2 | updated | in_progress |
| evt-3 | 3 | updated | won |
| evt-4 | 2 | stale | won |

## Проверить вручную

Запустите `python3 crm.py`. Пока он работает, выполните в другом терминале следующую команду два раза.

```sh
curl -i http://127.0.0.1:8765/webhooks/leads \
  -H 'Content-Type: application/json' \
  -d '{"event_id":"evt-1","lead_id":"lead-101","version":1,"service":"bot","status":"new"}'
```

Первый запрос создаст сделку в demo.sqlite, повтор вернёт duplicate. Затем поменяйте event_id на evt-2, version на 2 и status на in_progress. Повторите исходную команду и проверьте, что в ответе осталась версия 2. База сохраняется между перезапусками. Чтобы начать другую сделку, используйте новые lead_id и event_id.

## Почему три идентификатора

- **event_id** уникален для события. При повторной доставке отправитель сохраняет его. Попытка использовать тот же ключ с другими данными даёт HTTP 409.
- **lead_id** связывает все обновления одной заявки. Две независимые заявки человека могут иметь разные номера.
- **version** увеличивается у источника. Каждое сообщение описывает полное состояние. Старая версия игнорируется. Та же версия с новым ключом и прежними данными даёт unchanged, с изменёнными данными — HTTP 409.

Транзакция BEGIN IMMEDIATE объединяет проверку события с записью сделки. Если версии конфликтуют, новая запись события тоже откатывается. При обработке частичных изменений такой подход может потерять данные пропущенной версии. Для них требуется отдельный механизм восстановления порядка.

## Границы примера

Это локальная модель CRM. В ней нет авторизации, подключения к коммерческой CRM и фоновых попыток доставки. Не выставляйте учебный сервер в интернет. В рабочей интеграции понадобятся проверка подлинности источника, права доступа, ограничение запросов, мониторинг ошибок и правила хранения событий. Отдельный [пример transactional outbox](https://github.com/ilyazheprog/telegram-outbox-demo) показывает, как пережить перезапуск отправителя.

MIT · Ilya Zhenetskij

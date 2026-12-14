---
disable-model-invocation: true
name: publish-html-artifacts
description: Publish an existing static HTML report, demo, or site from any BB project on Cloudflare Pages or ChatGPT Sites and verify the public link. Use when asked to share an HTML artifact with someone outside BB, automate its deployment, or give it an expiration date.
---

# Публикация HTML-артефактов

Для публичной ссылки подготовь отдельную папку с `index.html` и связанными CSS, JS, изображениями и данными. Сохрани относительные пути. BB-блок `inline-vis` с HTML внутри сообщения сначала сохрани в файл. Сайт на Astro или Starlight сначала собери и возьми каталог сборки, обычно `dist/`. Для готового HTML сборка не нужна.

## Cloudflare Pages

Пользователь уже зарегистрировал аккаунт Cloudflare и подтвердил email. Вход в дашборд и авторизация CLI отдельные. Для деплоя из любого проекта используй Wrangler с действующим входом на машине или токеном Cloudflare Pages Edit, переданным безопасным способом. Проверь вход через `wrangler whoami`. Если его нет, запусти `wrangler login` и попроси пользователя однократно подтвердить доступ в браузере. Не сохраняй токены в навыке, репозитории или чате.

1. Уточни имя существующего проекта по конфигурации и запросу. Создай новый проект, только если нужен отдельный сайт. Для ручной публикации используй Direct Upload.
2. Разверни только папку с предназначенными для публикации файлами: `wrangler pages deploy <directory> --project-name <project> --branch <production-branch>`. При добавлении отчёта в общий проект разверни полный актуальный набор файлов, чтобы сохранить существующие страницы.
3. Открой итоговый URL без авторизации и проверь страницу и обязательные ресурсы. Для постоянной ссылки используй production URL `<project>.pages.dev` или нужный путь на нём. Публичный адрес по умолчанию открывается у любого, у кого есть ссылка.

Если пользователь выбрал загрузку через дашборд, используй Workers & Pages → Create application → Drag and drop your files. Браузерная загрузка принимает папку или ZIP. При выборе между Git и Direct Upload учитывай, что существующий проект Direct Upload нельзя переключить на Git-интеграцию.

На Free доступно 100 проектов на аккаунт. В первые 48 часов действуют дополнительные ограничения на создание проектов. Лимит на файл 25 MiB. Через дашборд загружается до 1 000 файлов, через Wrangler до 20 000. Несколько HTML-артефактов можно раздавать с одного проекта по разным путям.

## Срок жизни

У текущей production-версии Cloudflare Pages нет встроенного срока жизни. Если явно требуется автоудаление всего сайта, используй отдельный Pages-проект и одноразовую задачу в надёжном планировщике. В указанное время задача удаляет именно этот проект через Pages API и проверяет результат. Планировщик и его доступ настраиваются по запросу. Удаление проекта удаляет все его страницы.

Cloudflare автоматически очищает старые версии по лимиту хранения. Это не таймер для сайта. Если нужно снять отдельную страницу из общего проекта, опубликуй сборку без неё и учти доступность старых версий через их preview URL.

## ChatGPT Sites

Если запрошен Sites, используй подключённый плагин и его инструкции для статического сайта. Готовые файлы можно разместить без сборки. Проверь наличие режима Public и при явно запрошенной публичной публикации выставь его. Проверь URL без авторизации. BB Connect и Thread Pages дают доступ через BB, а BB-плагин Artifacts показывает уже опубликованные сайты.

## Источники

- [Cloudflare Pages Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/)
- [Вход в Wrangler](https://developers.cloudflare.com/workers/wrangler/commands/general/#login)
- [Деплой с API-токеном](https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/)
- [Ограничения Pages](https://developers.cloudflare.com/pages/platform/limits/)
- [Удаление Pages-проекта через API](https://developers.cloudflare.com/api/resources/pages/subresources/projects/methods/delete/)
- [Публикация в ChatGPT Sites](https://help.openai.com/en/articles/20001339-creating-and-using-chatgpt-sites)

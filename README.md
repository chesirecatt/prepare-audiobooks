# Prepare Audiobooks

[English version](README.en.md)

Codex plugin для аудита и безопасной подготовки MP3-аудиокниг к загрузке в Sirin и другие Android-плееры.

## Возможности

- проверка читаемости MP3, ID3 и встроенных обложек APIC;
- поиск отсутствующих тегов, сложной вложенности и риска неправильной сортировки;
- поиск точных дубликатов с подтверждением SHA-256;
- создание отдельной нормализованной библиотеки без изменения исходников;
- русские авторы, названия, циклы, номера книг и треков;
- локализованные ID3 и служебные подписи для десяти языков Steam;
- шаблон каталогов `Автор - Цикл - NN - Название`;
- преобразование PNG/WebP-обложек в JPEG через FFmpeg;
- контроль копирования до изменения ID3;
- жанронезависимый поиск по ISBN, DOI, автору и названию;
- кандидаты Open Library, Google Books, Crossref и ссылка поиска РГБ/РКП.

## Требования

- Python 3.10 или новее;
- [Mutagen](https://mutagen.readthedocs.io/);
- FFmpeg/ffprobe в `PATH`.

## Поддерживаемые языки

Набор основан на первой десятке [официального Steam Hardware & Software Survey](https://store.steampowered.com/hwsurvey?platform=combined), зафиксированной при выпуске версии 0.2.0 в июне 2026 года:

- английский (`en`);
- упрощённый китайский (`zh-CN`);
- русский (`ru`);
- испанский — Испания (`es-ES`);
- португальский — Бразилия (`pt-BR`);
- немецкий (`de`);
- японский (`ja`);
- французский (`fr`);
- польский (`pl`);
- корейский (`ko`).

Поле `language` в манифесте управляет `TLAN`, жанром, создаваемыми названиями треков, языком аннотации и описанием обложки. Автор, название, цикл и `description` задаются в манифесте уже на нужном языке. Sirin показывает `COMM` как описание книги, поэтому служебный URL хранится отдельно в `TXXX:METADATA_SOURCE`.

Рейтинг Steam меняется со временем; состав локалей версии 0.2.0 фиксирован и не изменяется автоматически.

Установка Python-зависимости в виртуальное окружение:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Установка

Репозиторий — одновременно Codex plugin и Claude Code plugin. Полезная нагрузка общая (`skills/prepare-audiobooks` со `SKILL.md`, скриптами и справкой), различаются только манифесты: `.codex-plugin/` для Codex и `.claude-plugin/` для Claude Code.

### Codex

После клонирования добавьте плагин из настроенного локального marketplace либо скопируйте каталог `skills/prepare-audiobooks` в пользовательский каталог skills. Для repo-scoped использования:

```bash
mkdir -p .agents/skills
cp -a skills/prepare-audiobooks .agents/skills/
```

Начните новый сеанс Codex и вызовите `$prepare-audiobooks`.

### Claude Code

Через marketplace (рекомендуется):

```
/plugin marketplace add chesirecatt/prepare-audiobooks
/plugin install prepare-audiobooks@chesirecatt-audiobooks
```

Либо скопируйте скил в личный каталог вручную:

```bash
mkdir -p ~/.claude/skills
cp -a skills/prepare-audiobooks ~/.claude/skills/
```

Начните новый сеанс и вызовите `/prepare-audiobooks` — либо Claude подхватит скил автоматически по описанию.

## Использование скриптов

Поиск метаданных не изменяет аудиофайлы и всегда требует подтверждения кандидата:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/research_metadata.py \
  --isbn 978-5-17-118366-0 --rsl --output metadata.json
```

Параметр `--rsl` включает экспериментальный browser-adapter: он создаёт анонимную CSRF-сессию, выполняет read-only поиск и разбирает видимые каталожные карточки. Это каталог РГБ, а не прямой API или лицензионная выгрузка РКП. Внутренний endpoint и HTML не документированы, поэтому кандидаты остаются на ручном подтверждении.

Read-only аудит:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/audit_library.py /path/to/audiobooks
```

Аудит с вычислением SHA-256 для файлов одинакового размера:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/audit_library.py \
  /path/to/audiobooks --hash-duplicates
```

Скопируйте `manifest.example.json`, заполните подтверждённые метаданные и сначала проверьте план:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/normalize_from_manifest.py \
  manifest.json --check
```

После проверки создайте новую библиотеку:

```bash
.venv/bin/python skills/prepare-audiobooks/scripts/normalize_from_manifest.py \
  manifest.json
```

Сборщик откажется перезаписывать существующий результат. Исходные MP3 не изменяются.

## Ограничения

- автоматизация рассчитана на MP3 и ID3;
- найденные библиографические сведения, обложки и номера циклов должны быть проверены человеком;
- автоматический перевод библиографических данных не выполняется;
- скрипт не скачивает обложки: передайте локальный проверенный файл через `cover`;
- полное декодирование всего аудиопотока не выполняется;
- для больших библиотек SHA-256 требует дополнительного времени на чтение данных.

## Конфиденциальность и авторские права

Не публикуйте манифесты с личными путями, сами аудиокниги или обложки без разрешения правообладателей. Ответственность за законность исходных файлов, тегов и изображений несёт пользователь.

## Разработка и проверка

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile skills/prepare-audiobooks/scripts/*.py
```

## Лицензия

Код распространяется по лицензии MIT. Лицензия не распространяется на обрабатываемые аудиофайлы, метаданные и обложки.

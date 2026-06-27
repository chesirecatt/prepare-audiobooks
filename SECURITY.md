# Безопасность

Сообщайте об уязвимостях через приватный канал владельца репозитория, если он указан в профиле публикации. Не создавайте публичный issue с секретами или персональными путями.

Скрипты работают с локальными файлами и могут потреблять значительный объём диска. Они не должны запускаться с правами root. Сборщик отказывается перезаписывать существующий каталог назначения.

## Security

Report vulnerabilities through the repository owner's private contact channel when one is available. Never open a public issue containing secrets or private filesystem paths.

The scripts process local files and may consume substantial disk space. Do not run them as root. The builder refuses to overwrite an existing output directory.

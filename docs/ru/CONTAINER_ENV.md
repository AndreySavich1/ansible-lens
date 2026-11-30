<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="120" height="120" />
</p>

<h1 align="center">Прокидка переменных в контейнер</h1>

<p align="center">
  SSH · Vault · Git · OAuth · порты · offline-образ<br/>
  <em>Ansible Lens · инструкция для админов</em>
</p>

<p align="center">
  <a href="README.md">← К индексу docs</a> ·
  <a href="GUIDE.md">Полное руководство</a> ·
  <a href="../../.env.example">.env.example</a>
</p>

---

## Зачем это нужно

Ansible Lens работает **внутри Docker**. Чтобы Preview/Apply, clone private-репо и расшифровка Vault работали, контейнеру нужно передать:

- пути к **файлам** на хосте (SSH-ключ, vault password) — через **volume mount**;
- **строковые настройки** (URL, токены, порт) — через **`.env` / `environment`**.

Рекомендуемая модель для секретов: **файл на диске хоста → mount read-only**, а не plaintext в compose.

---

## Быстрый чеклист

| Что | Как передать | Обязательно? |
| --- | --- | --- |
| Порт UI | `LENS_PORT` в `.env` | Нет (default `4242`) |
| Публичный URL | `AUTH_PUBLIC_URL` | Да для OAuth / прод |
| Ansible Git (авто) | `LENS_REPO_URL` + `TOKEN` + … | Нет (можно в UI) |
| Deploy SSH key | `LENS_SSH_KEY` + volume | Да для реальных прогонов |
| Vault password | `LENS_VAULT_PASSWORD_FILE` + volume | Если в репо есть vault |
| Remote user | `ANSIBLE_REMOTE_USER` | Если нет в inventory |
| Шифрование в БД | `REPO_TOKEN_KEY` | Рекомендуется в проде |
| OAuth | `*_OAUTH_*` | Опционально |

---

## 1. Подготовка файлов на хосте

```bash
# Пример путей — подставьте свои
ls -la /home/deploy/.ssh/id_ed25519          # private deploy key
ls -la /home/deploy/secrets/ansible_vault_pass   # одна строка — пароль vault
chmod 600 /home/deploy/.ssh/id_ed25519
chmod 600 /home/deploy/secrets/ansible_vault_pass
```

Файл vault password — обычный текстовый файл с **одной строкой** (пароль Ansible Vault), без кавычек.

---

## 2. Файл `.env`

```bash
cd ansible-lens
cp .env.example .env
```

Минимальный рабочий пример:

```bash
# --- UI / auth ---
AUTH_PUBLIC_URL=http://lens.example.com:4242
AUTH_REQUIRED=true
LENS_PORT=4242

# --- Шифрование секретов в SQLite (задайте один раз и не меняйте без миграции) ---
REPO_TOKEN_KEY=замените-на-длинную-случайную-строку

# --- Пути к файлам НА ХОСТЕ (для docker-compose.override) ---
LENS_SSH_KEY=/home/deploy/.ssh/id_ed25519
LENS_VAULT_PASSWORD_FILE=/home/deploy/secrets/ansible_vault_pass

# --- Опционально: fallback SSH user ---
ANSIBLE_REMOTE_USER=deploy

# --- Опционально: автоподключение ansible-репо при первом старте ---
# LENS_REPO_URL=https://gitlab.example.com/org/ansible-infra.git
# LENS_REPO_BRANCH=main
# LENS_REPO_TOKEN=glpat-xxxxxxxx
# LENS_REPO_NAME=ansible-infra
```

Полный список — в [`.env.example`](../../.env.example).

---

## 3. Override: mount SSH и Vault

```bash
cp docker-compose.override.example.yml docker-compose.override.yml
```

Содержимое (уже в example):

```yaml
services:
  ansible-lens:
    environment:
      ANSIBLE_REMOTE_USER: ${ANSIBLE_REMOTE_USER:-}
      ANSIBLE_VAULT_PASSWORD_FILE: /run/lens_vault_pass
    volumes:
      - ${LENS_SSH_KEY}:/run/lens_host_key:ro
      - ${LENS_VAULT_PASSWORD_FILE}:/run/lens_vault_pass:ro
```

Что происходит внутри:

| На хосте | В контейнере | Кто использует |
| --- | --- | --- |
| `$LENS_SSH_KEY` | `/run/lens_host_key` → копируется в `/tmp/lens_ssh_key` (600) | `ANSIBLE_PRIVATE_KEY_FILE` для playbook |
| `$LENS_VAULT_PASSWORD_FILE` | `/run/lens_vault_pass` | `ANSIBLE_VAULT_PASSWORD_FILE` для playbook / vault view |

Запуск:

```bash
docker compose up -d
# или после смены env:
docker compose up -d --force-recreate
```

---

## 4. Как проверить, что дошло

```bash
# Контейнер жив
docker compose ps

# SSH-ключ внутри
docker exec ansible-lens-ansible-lens-1 ls -la /run/lens_host_key /tmp/lens_ssh_key

# Vault password file
docker exec ansible-lens-ansible-lens-1 ls -la /run/lens_vault_pass
docker exec ansible-lens-ansible-lens-1 wc -c /run/lens_vault_pass

# Env (без печати секретов целиком)
docker exec ansible-lens-ansible-lens-1 printenv | grep -E 'ANSIBLE_|AUTH_|LENS_|REPO_' | sed 's/=.*/=***/'
```

В UI:

- **Settings → health** — SSH / Vault = ok  
- **Settings → Ansible Vault** — chip «смонтирован» или «сохранён» + «расшифровка включена»  
- **Repository** → открыть `**/vault.yml` — должен расшифроваться (если пароль верный)

---

## 5. Альтернативы: не только mount

### SSH

| Способ | Когда |
| --- | --- |
| **Mount** (`LENS_SSH_KEY`) | Рекомендуется для прода |
| **Settings → SSH** | Быстрый тест; ключ в SQLite (encrypted) |

### Vault

| Способ | Когда |
| --- | --- |
| **Mount** (`LENS_VAULT_PASSWORD_FILE`) | Рекомендуется |
| **Settings → Ansible Vault** | Один раз в UI; encrypted в БД |
| **Env** `LENS_VAULT_PASSWORD=...` | Работает, но пароль в env — хуже |

Приоритет пароля vault: **Settings (stored)** → **env** → **mount**.

### Git token

| Способ | Когда |
| --- | --- |
| **Settings → Repository** | Обычно |
| **`LENS_REPO_TOKEN`** в `.env` | Автоподключение при первом старте |

Токен в БД шифруется; для стабильности задайте `REPO_TOKEN_KEY`.

---

## 6. Inventory: что писать для SSH

На хостах в ansible-репо:

```yaml
ansible_user: deploy
# при необходимости явно:
# ansible_ssh_private_key_file: /tmp/lens_ssh_key
```

**Не** указывайте `~/.ssh/id_ed25519` с ноутбука разработчика — внутри контейнера этого пути нет. Lens сам выставляет `ANSIBLE_PRIVATE_KEY_FILE` при mount/Settings.

---

## 7. OAuth (опционально)

В `.env` (см. `.env.example`):

```bash
AUTH_PUBLIC_URL=https://lens.example.com
GITLAB_OAUTH_CLIENT_ID=...
GITLAB_OAUTH_CLIENT_SECRET=...
GITLAB_OAUTH_BASE_URL=https://gitlab.example.com
```

Без корректного `AUTH_PUBLIC_URL` редиректы OAuth ломаются.

---

## 8. Offline-образ + те же переменные

На машине сборки:

```bash
docker build -t ansible-lens:1.0.0 .
docker save ansible-lens:1.0.0 | gzip > ansible-lens-1.0.0.tar.gz
```

На хосте:

```bash
gunzip -c ansible-lens-1.0.0.tar.gz | docker load
# .env: LENS_IMAGE_TAG=1.0.0
# + LENS_SSH_KEY, LENS_VAULT_PASSWORD_FILE, ...
cp docker-compose.prod.example.yml docker-compose.prod.yml

docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.override.yml up -d --no-build --force-recreate
```

Mount SSH/Vault **те же**, что и при обычном `up --build`.

---

## 9. Типовые ошибки

| Симптом | Причина | Что сделать |
| --- | --- | --- |
| `Permission denied` / unreachable | Нет ключа в контейнере | Проверить `LENS_SSH_KEY`, override, `ls` внутри |
| Vault decrypt failed | Неверный файл / пароль | Сверить содержимое vault file; chip в Settings |
| Compose ругается на volume | Переменная пустая | Задать `LENS_SSH_KEY` и `LENS_VAULT_PASSWORD_FILE` в `.env` |
| После recreate пропали настройки | Сделали `down -v` | Volume удалён — подключать репо заново |
| Старый override без Vault | Старый файл | Скопировать свежий `override.example` |

Если нужен **только SSH** без Vault, в override можно временно убрать строку с vault volume — иначе compose потребует заданный `LENS_VAULT_PASSWORD_FILE`. Либо укажите оба пути, даже если vault пока не используете (пустой/заглушка не подойдёт для расшифровки — нужен реальный пароль, когда vault есть в репо).

Практичный вариант «только SSH»: оставить в override только SSH volume:

```yaml
services:
  ansible-lens:
    environment:
      ANSIBLE_REMOTE_USER: ${ANSIBLE_REMOTE_USER:-}
    volumes:
      - ${LENS_SSH_KEY}:/run/lens_host_key:ro
```

Vault потом добавить mount или через Settings.

---

## 10. Сводка путей внутри контейнера

| Назначение | Путь в контейнере |
| --- | --- |
| Mounted SSH key | `/run/lens_host_key` |
| Runtime SSH key (600) | `/tmp/lens_ssh_key` |
| Mounted vault password | `/run/lens_vault_pass` |
| Runtime vault password (из Settings) | `/tmp/lens_vault_pass` |
| SQLite + secrets | `/data/` |
| Клон ansible-репо | `/data/repos/<LENS_REPO_NAME>/` |

---

<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="48" height="48" /><br/>
  <sub>Ansible Lens · см. также <a href="GUIDE.md">полное руководство</a></sub>
</p>

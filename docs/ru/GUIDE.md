<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="120" height="120" />
</p>

<h1 align="center">Ansible Lens — полное руководство</h1>

<p align="center">
  Пользовательская и техническая документация (RU)<br/>
  <em>Для передачи в рабочий репозиторий и внедрения в команду</em>
</p>

<p align="center">
  <a href="README.md">Индекс docs</a> ·
  <a href="CONTAINER_ENV.md">SSH / Vault / env в контейнер</a> ·
  <a href="../en/README.md">Docs (EN)</a> ·
  <a href="../../README.md">README</a>
</p>

---

Документ для передачи в рабочий репозиторий и внедрения в команду.  
Содержит **пользовательскую** и **техническую** части. Код приложения этим документом не меняется.

---

## Содержание

1. [Для руководства: зачем это нужно](#1-для-руководства-зачем-это-нужно)
2. [Для пользователей](#2-для-пользователей)
3. [Установка и запуск](#3-установка-и-запуск)
4. [Подключение Ansible-репозитория](#4-подключение-ansible-репозитория)
5. [SSH, Vault, окружения](#5-ssh-vault-окружения)
6. [Разделы UI](#6-разделы-ui)
7. [Типовой рабочий день](#7-типовой-рабочий-день)
8. [Техническое устройство](#8-техническое-устройство)
9. [Конфигурация и деплой](#9-конфигурация-и-деплой)
10. [Перенос образа без интернета на хосте](#10-перенос-образа-без-интернета-на-хосте)
11. [Обновление и бэкап](#11-обновление-и-бэкап)
12. [Безопасность](#12-безопасность)
13. [Частые проблемы](#13-частые-проблемы)
14. [Чеклист внедрения](#14-чеклист-внедрения)
15. [Приложение: прокидка переменных в контейнер](#15-приложение-прокидка-переменных-в-контейнер)

---

## 1. Для руководства: зачем это нужно

### Проблема

Крупный Ansible-репозиторий трудно «видеть целиком»: хосты в YAML/INI, переменные слоями, роли из Galaxy, непонятно какой playbook за что отвечает. Preview/apply обычно делают вручную в терминале; история и аудит размазаны.

### Решение

**Ansible Lens** — внутренняя веб-панель поверх **вашего** Git-репозитория с Ansible.

- Ansible **остаётся** движком (`ansible-playbook` внутри контейнера).
- Источник правды — **Git** (inventory, vars, playbooks), не отдельная БД хостов.
- Lens даёт карту, трассировку переменных, preview (`--check --diff`), apply и историю прогонов.

### Зачем внедрять

| Эффект | Как |
| --- | --- |
| Меньше риска на проде | Обязательный preview с diff до apply |
| Быстрее разбор инцидентов | Variable Trace: откуда значение и кто «победил» |
| Онбординг | Новый человек видит структуру без знания всего репо |
| Прозрачность | History + Activity: кто что запускал |
| Низкая стоимость | Один Docker-контейнер, без AWX/тяжёлой платформы |

### Чем это не является

- Не замена Ansible / Git.
- Не AWX, Semaphore или CI «вместо» Ansible.
- Не отдельный учёт серверов — только то, что в inventory репозитория.

---

## 2. Для пользователей

### 2.1. Одной фразой

Lens — «карта и пульт» над ansible-репозиторием: смотреть инфраструктуру, понимать переменные, безопасно проверять изменения, при необходимости применять их.

### 2.2. Первый вход

1. Откройте UI: `http://<хост>:4242` (или ваш `LENS_PORT` / публичный URL).
2. Логин по умолчанию: **`admin`** / **`LensAdmin4242`**.
3. Сразу после первого входа Lens попросит задать новый пароль, без этого работать нельзя. Подсказка со стандартным логином исчезает со страницы входа, как только пароль сменён.
4. Используйте **один** канонический URL (всегда `localhost` или всегда FQDN) — иначе сессионные cookies «ломаются».

Пока репозиторий не подключён, приложение пустое — это нормально.

### 2.3. Шапка: project и environment

- **Project** — Ansible-проект из `inventories/<имя>/` (с файлом hosts).
- **Environment** (Development / Staging / Production) — контекст прав и фильтрации хостов, **не** отдельный inventory.  
  Apply на **production** строже (подтверждение + обычно права Admin).

### 2.4. Базовые сценарии

**Посмотреть хосты** → Hosts / Inventory.  
**Откуда переменная** → Variables → выбрать хост и переменную → лестница precedence справа.  
**Безопасный прогон** → Deployments → playbook + limit (+ tags) → Preview → смотреть diff.  
**Применить** → Apply только после preview того же snapshot.  
**История** → Runs.  
**Кто что делал** → Activity.

### 2.5. Правила команды

1. На первых прогонах всегда указывайте **Limit** (хост или группа).
2. Сначала Preview, потом Apply.
3. Tags — это теги задач Ansible, не имена ролей (`docker` ≠ `clinty.docker`).
4. Хосты и vars правятся в Git (или осознанно через формы Lens); после изменений — Sync + Reindex.

---

## 3. Установка и запуск

### 3.1. Требования

| Что | Зачем |
| --- | --- |
| Docker + Docker Compose | Запуск сервиса |
| Git-репозиторий Ansible | Inventory, playbooks, roles |
| Токен clone (для private) | Первый clone / sync |
| Сеть до Git и до целевых хостов по SSH | Индексация и прогоны |
| Deploy SSH-ключ | Preview/apply на хосты |
| Публичный ключ в `authorized_keys` на хостах | Иначе SSH не пустит |

На машине с Lens **отдельный Ansible ставить не нужно** — он внутри образа.

### 3.2. Быстрый старт (сборка на хосте)

```bash
git clone <URL-репозитория-ansible-lens>.git
cd ansible-lens
docker compose up -d --build
```

UI: **http://localhost:4242**.

Данные: Docker volume `lens-data` → внутри контейнера `/data` (SQLite, клоны репо, collections).

### 3.3. Опциональный `.env`

```bash
cp .env.example .env
# заполните только нужное (см. раздел 9)
```

---

## 4. Подключение Ansible-репозитория

### Через UI

1. **Settings → Repository**.
2. URL, ветка, токен (для private).
3. Clone.
4. **Reindex** (и при необходимости Sync roles / Galaxy).

### Через env (автоподключение при первом старте)

```bash
LENS_REPO_URL=https://gitlab.example.com/org/ansible-infra.git
LENS_REPO_TOKEN=...
LENS_REPO_BRANCH=main
LENS_REPO_NAME=ansible-infra
AUTH_PUBLIC_URL=https://lens.example.com
REPO_TOKEN_KEY=длинная-случайная-строка
```

После `docker compose up -d --build` репозиторий подтянется сам.

### Что должно появиться

В селекторе проектов — папки `inventories/<имя>/` **с hosts-файлом**.  
Playbook-only папки (например `playbooks/common`) проектами **не** становятся.

Сузить список проектов в ansible-репозитории:

```yaml
# .ansible-lens/projects.yml
projects:
  - BIZDEV
  - ERIPID
```

---

## 5. SSH, Vault, окружения

> **Подробная пошаговая инструкция** (`.env`, override, `docker exec`, offline, типовые ошибки):  
> **[CONTAINER_ENV.md](CONTAINER_ENV.md)** — как прокинуть все переменные в контейнер.

### 5.1. SSH для прогонов (рекомендуется mount)

Это **не** настройка SSH-роли на серверах. Это ключ, которым **контейнер Lens** заходит на managed-хосты при Preview/Apply.

```bash
cp docker-compose.override.example.yml docker-compose.override.yml
```

В `.env`:

```bash
LENS_SSH_KEY=/home/deploy/.ssh/id_ed25519
# ANSIBLE_REMOTE_USER=deploy   # если inventory не задаёт ansible_user
```

```bash
docker compose up -d
```

Внутри:

1. Ключ монтируется как `/run/lens_host_key` (ro).
2. Entrypoint копирует в `/tmp/lens_ssh_key` с правами `600`.
3. Для playbook выставляется `ANSIBLE_PRIVATE_KEY_FILE`.

В inventory предпочтительно:

```yaml
ansible_user: deploy
# ansible_ssh_private_key_file: /tmp/lens_ssh_key   # при необходимости явно
```

Не указывайте `~/.ssh/...` с точки зрения хоста разработчика — в контейнере этого пути нет.

**Альтернатива:** Settings → SSH — вставить private key (хранится зашифрованно). Для продакшена лучше mount.

### 5.2. Ansible Vault

Lens **не показывает** vault-секреты в UI как «кнопку расшифровать в списке», но:

- с настроенным паролем **Variable Trace** и **Repository** могут расшифровывать vault-файлы;
- Preview/Apply получают `ANSIBLE_VAULT_PASSWORD_FILE` для реального `ansible-playbook`.

Способы задать пароль (приоритет: Settings → env → mount):

| Способ | Как |
| --- | --- |
| Mount | `LENS_VAULT_PASSWORD_FILE=/path/.vault_pass` + volume в override |
| Env | `LENS_VAULT_PASSWORD=...` (хуже по безопасности) |
| Settings → Ansible Vault | Один раз ввести; хранится зашифрованно в SQLite (как Git token) |

Пример override (уже в `docker-compose.override.example.yml`):

```yaml
environment:
  ANSIBLE_VAULT_PASSWORD_FILE: /run/lens_vault_pass
volumes:
  - ${LENS_VAULT_PASSWORD_FILE}:/run/lens_vault_pass:ro
```

В списке Variables слева секреты остаются как `[ SECRET ]` — смотрите **правую** панель Trace или файл `vault.yml` в Repository.

### 5.3. Environment в шапке

Контекст прав и (при наличии маркеров) фильтрации хостов. Хосты без маркеров env часто видны во всех окружениях.

---

## 6. Разделы UI

| Раздел | Путь | Назначение |
| --- | --- | --- |
| Overview | `/` | Сводка по репо и индексу |
| Infrastructure | `/infrastructure` | Карта связей; клик pin → инспектор снизу |
| Services | `/services` | Сервисы / playbooks |
| Hosts | `/hosts` | Хосты из inventory |
| Variables | `/variables` | Variable Trace, поиск, правка vars (по правам) |
| Inventory | `/inventory` | Структура групп |
| Deployments | `/deployments` | Preview / Apply: конфиг, command preview, tasks, diff |
| Runs | `/runs` | История прогонов, фильтры, мобильные карточки |
| Activity | `/activity` | Аудит действий |
| Roles / Shared | `/roles`, `/shared` | Роли и requirements |
| Repository | `/repository` | Просмотр файлов клона (vault может расшифровываться) |
| Settings | `/settings` | Репо, sync, health, SSH, Vault, OAuth |
| Profile | `/profile` | Пароль, пользователи (admin) |

### Deployments (кратко)

1. Configure — playbook, limit, tags (chips ролей).
2. Preview — dry-run `--check --diff`.
3. Apply — тот же snapshot без `--check`.

На экране: stepper, preview команды, summary tiles, hosts touched / tasks with diff, Task explorer, Review changes с цветным diff и ссылками в Variables.

---

## 7. Типовой рабочий день

1. Settings → Sync repository (+ Sync roles при обновлении Galaxy).
2. Reindex после существенных правок inventory/playbooks.
3. Выбрать project / environment.
4. Deployments → limit → Preview → ревью diff.
5. Apply при необходимости.
6. Runs / Activity — контроль и аудит.

Без Reindex UI может показывать устаревшую картину.

---

## 8. Техническое устройство

### 8.1. Высокоуровневая схема

```
Инженер → браузер (UI)
              ↓  /api/*
         Ansible Lens (один Docker-контейнер)
           nginx → Node SSR (UI) + FastAPI (API)
              ↓
         /data: SQLite + клон Git + collections
              ↓
         ansible-playbook / ansible-galaxy / ansible-vault
              ↓ SSH
         целевые хосты
```

### 8.2. Стек

| Слой | Технологии |
| --- | --- |
| Frontend | React, TanStack Router/Start, Tailwind |
| Backend | FastAPI, индексация репо в память, SQLite (настройки, audit, runs, сессии) |
| Исполнение | `ansible-playbook`, `ansible-galaxy`, `ansible-vault` в контейнере |
| Доставка | Один multi-stage Dockerfile, порт 4242 |

### 8.3. Что хранится где

| Данные | Место |
| --- | --- |
| Хосты, группы, vars, playbooks | Git (клон в `/data/repos/...`) |
| Индекс для UI | Память процесса API (пересобирается Reindex/Sync) |
| Пользователи, токены, SSH/Vault (encrypted), runs, audit | SQLite `/data/ansible-lens.db` |
| Galaxy collections | `/data/ansible/collections` и т.п. |

**Важно:** `docker compose up --force-recreate` **не** удаляет volume.  
Полный сброс данных Lens: `docker compose down -v`.

### 8.4. Проекты и inventory

- Проект = `inventories/<имя>/` с реальным hosts-файлом (`hosts.yml` предпочтительнее `hosts.ini`).
- При добавлении хостов через UI запись идёт в существующий YAML inventory; `hosts.ini` не должен затенять `hosts.yml`.
- Allowlist: `.ansible-lens/projects.yml` в ansible-репо.
- Окружения: эвристики / `.ansible-lens/environments.yml`.

### 8.5. Preview / Apply

1. UI шлёт запрос в API.
2. API собирает безопасный argv `ansible-playbook` (inventory проекта, allowlist playbook, limit, tags).
3. В env подставляются SSH и Vault (если настроены).
4. Результат парсится (tasks, diff, summary), пишется в историю runs.
5. Apply берёт snapshot preview и запускает **без** `--check`.

### 8.6. Секреты и redaction

- Имена/`vault_*` / blobs `$ANSIBLE_VAULT` помечаются secret; в API/логах по возможности `[ SECRET ]`.
- Git token, SSH key (stored), Vault password (stored) — шифрование через `REPO_TOKEN_KEY` / внутренние ключи в `/data/.secrets`.
- Запись «секретоподобных» ключей через API vars намеренно ограничена.

### 8.7. CI

GitHub Actions (`.github/workflows/ci.yml`):

1. **api** — pytest backend.
2. **web** — `npm ci`, typecheck, build.
3. **docker** — сборка образа без push.

CI **не** деплоит на ваш хост.

### 8.8. Структура репозитория Lens (ориентир)

```
ansible-lens/
  src/                 # UI
  backend/app/         # FastAPI, indexing, execution, security
  docker/              # entrypoint, nginx
  Dockerfile
  docker-compose.yml
  docker-compose.override.example.yml
  docker-compose.prod.example.yml
  .env.example
  docs/                # эта документация
```

---

## 9. Конфигурация и деплой

### 9.1. Основные переменные

| Переменная | Назначение |
| --- | --- |
| `AUTH_PUBLIC_URL` | Публичный URL UI (OAuth) |
| `AUTH_REQUIRED` | Требовать логин |
| `LENS_PORT` | Порт на хосте (default 4242) |
| `LENS_REPO_*` | Автоподключение репо |
| `LENS_SSH_KEY` | Путь к private key на хосте |
| `LENS_VAULT_PASSWORD_FILE` | Путь к vault password file на хосте |
| `LENS_VAULT_PASSWORD` | Vault password через env (нежелательно) |
| `LENS_IMAGE_TAG` | Тег образа для offline compose |
| `ANSIBLE_REMOTE_USER` | Fallback SSH user |
| `REPO_TOKEN_KEY` | Стабильный ключ шифрования секретов в БД |
| `DATABASE_PATH` / `REPOS_ROOT` | Пути внутри контейнера |
| `ANSIBLE_INFRA_PATH` | **Только dev** — локальный checkout вместо clone |

Полный шаблон: [`.env.example`](../../.env.example).

### 9.2. Compose-файлы

| Файл | Роль |
| --- | --- |
| `docker-compose.yml` | Базовый сервис + volume |
| `docker-compose.override.example.yml` | Пример SSH + Vault mount → копировать в `docker-compose.override.yml` (gitignore) |
| `docker-compose.prod.example.yml` | Offline: `image:` без build на хосте |

Не коммитьте `.env` и `docker-compose.override.yml` с секретами.

---

## 10. Перенос образа без интернета на хосте

Когда на рабочем хосте нет доступа к Docker Hub / PyPI / npm:

### На машине со сборкой

```bash
cd ansible-lens
docker build -t ansible-lens:1.0.0 .
docker save ansible-lens:1.0.0 | gzip > ansible-lens-1.0.0.tar.gz
scp ansible-lens-1.0.0.tar.gz user@host:/tmp/
```

### На хосте

```bash
gunzip -c /tmp/ansible-lens-1.0.0.tar.gz | docker load
docker images | grep ansible-lens

cp docker-compose.prod.example.yml docker-compose.prod.yml
# в .env: LENS_IMAGE_TAG=1.0.0

docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.override.yml up -d --no-build --force-recreate
```

Имя/тег после `docker load` должны совпасть с `image:` в compose.  
Если compose ищет `:latest`, а у вас `:1.0.0` — поправьте тег или сделайте `docker tag ...`.

---

## 11. Обновление и бэкап

### Обновление кода Lens

```bash
cd ansible-lens
git pull
docker compose up -d --build
# или offline: новый tar → load → up --no-build --force-recreate
```

После обновления: Sync + Reindex при необходимости. Hard refresh браузера.

### Бэкап

Бэкапьте volume `lens-data` (или каталог с SQLite и `repos/`).  
Храните отдельно `REPO_TOKEN_KEY` и vault/SSH материалы хоста.

### Полный сброс Lens (не трогает Git remote)

```bash
docker compose down -v
docker compose up -d --build   # или --no-build с готовым образом
```

После сброса снова подключите репо. Хосты вернутся такими, какими они **в Git**, не «из памяти» Lens.

---

## 12. Безопасность

1. UI только во внутренней сети / VPN; auth включён.
2. Смените пароль `admin` сразу.
3. SSH и Vault — предпочтительно **mount файлов**, не вставка в Settings.
4. Не коммитьте `.env`, keys, override с секретами.
5. Production Apply — только с limit и после preview.
6. Ротация Git tokens и `REPO_TOKEN_KEY` по политике компании.
7. Логи runs редактируются (redaction), но не полагайтесь только на это для compliance.

---

## 13. Частые проблемы

| Симптом | Что проверить |
| --- | --- |
| Пустой UI / нет хостов | Репо подключено? Reindex? Есть hosts в inventory Git? |
| Один хост вместо многих | В клоне/`Git` нет лишнего `hosts.ini` рядом с полным `hosts.yml`? Sync + Reindex |
| Лишние проекты | Только `inventories/<имя>/` с hosts; allowlist `.ansible-lens/projects.yml` |
| После recreate «всё как было» | Volume `lens-data` жив; или `LENS_REPO_*` снова клонировал тот же Git |
| SSH unreachable | Public key, user, сеть, mount private key; не `~/.ssh` с ноутбука |
| Preview почти пустой | Неверные `--tags` |
| Vault не расшифровывается | Пароль в Settings/mount; chip «расшифровка включена»; смотреть Trace/Repository, не список слева |
| Старый UI | `--build` / новый image + hard refresh |
| Порт 4242 «не тот» | Один Docker daemon / один listener |
| Белый экран / API 500 | Settings/логи контейнера; UI показывает ошибку backend вместо пустого экрана |

---

## 14. Чеклист внедрения

1. Хост с Docker в сети до Git и целевых машин.
2. Развернуть Lens (`up --build` или offline load).
3. Сменить пароль admin; завести пользователей / OAuth при необходимости.
4. Зафиксировать `AUTH_PUBLIC_URL` и `REPO_TOKEN_KEY`.
5. Подключить ansible-репозиторий + token → Reindex.
6. Mount SSH key (+ Vault password file).
7. Проверить Hosts / Variables / Infrastructure.
8. Первый Preview с `--limit` на один хост/группу.
9. Ревью diff → Apply только осознанно.
10. Бэкап volume; ограничить доступ к UI.
11. Обучить команду сценарию Preview → Apply и Variable Trace.

---

## 15. Приложение: прокидка переменных в контейнер

Полная инструкция вынесена в отдельный документ (удобно отдавать админам отдельно):

### → [CONTAINER_ENV.md](CONTAINER_ENV.md)

Кратко:

```bash
cp .env.example .env
# LENS_SSH_KEY=...
# LENS_VAULT_PASSWORD_FILE=...
# REPO_TOKEN_KEY=...
# AUTH_PUBLIC_URL=...

cp docker-compose.override.example.yml docker-compose.override.yml
docker compose up -d --force-recreate
```

| На хосте | В контейнере |
| --- | --- |
| `$LENS_SSH_KEY` | `/run/lens_host_key` → `/tmp/lens_ssh_key` |
| `$LENS_VAULT_PASSWORD_FILE` | `/run/lens_vault_pass` |

Проверка: Settings → health (SSH / Vault ok) или `docker exec … ls /run/lens_*`.

---

## Куда смотреть в репозитории

| Файл | Содержание |
| --- | --- |
| [`README.md`](../../README.md) | EN quick start |
| [`docs/ru/README.md`](README.md) | Индекс документации (RU) |
| [`docs/en/README.md`](../en/README.md) | Индекс документации (EN) |
| [`docs/ru/GUIDE.md`](GUIDE.md) | Этот документ |
| [`docs/en/GUIDE.md`](../en/GUIDE.md) | Полное руководство (EN) |
| [`docs/ru/CONTAINER_ENV.md`](CONTAINER_ENV.md) | SSH / Vault / env в контейнер |
| [`docs/en/CONTAINER_ENV.md`](../en/CONTAINER_ENV.md) | То же (EN) |
| [`.env.example`](../../.env.example) | Все env |
| [`docker-compose.yml`](../../docker-compose.yml) | Базовый compose |
| [`docker-compose.override.example.yml`](../../docker-compose.override.example.yml) | SSH + Vault |
| [`docker-compose.prod.example.yml`](../../docker-compose.prod.example.yml) | Offline image |
| [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) | CI |

Если UI расходится с документом — приоритет у поведения текущей версии после `git pull` и пересборки образа.

---

<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="56" height="56" /><br/>
  <sub>Ansible Lens · Visual control plane for Ansible</sub>
</p>

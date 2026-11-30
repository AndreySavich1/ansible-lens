<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="120" height="120" />
</p>

<h1 align="center">Документация Ansible Lens</h1>

<p align="center">
  <strong>Visual control plane for Ansible</strong><br/>
  Карта и пульт над вашим Git-репозиторием с Ansible
</p>

<p align="center">
  <a href="GUIDE.md">Полное руководство</a> ·
  <a href="CONTAINER_ENV.md">Переменные в контейнер</a> ·
  <a href="../en/README.md">Docs (EN)</a> ·
  <a href="../../README.md">README</a>
</p>

---

## Навигация

| Документ | Для кого | Содержание |
| --- | --- | --- |
| **[GUIDE.md](GUIDE.md)** | Пользователи, админы, DevOps, руководство | Полное руководство: зачем, установка, UI, архитектура, offline-образ, безопасность, FAQ |
| **[CONTAINER_ENV.md](CONTAINER_ENV.md)** | Админы / DevOps | Как прокинуть в контейнер SSH, Vault, Git token, OAuth и прочие переменные |
| **[../en/README.md](../en/README.md)** | English readers | English documentation index |
| **[../../README.md](../../README.md)** | Разработчики | Quick start (EN), локальная разработка, CI |

---

## С чего начать

| Роль | Документ |
| --- | --- |
| Руководитель / тимлид | [GUIDE.md §1](GUIDE.md#1-для-руководства-зачем-это-нужно) |
| Пользователь Ansible | [GUIDE.md §2, §6, §7](GUIDE.md#2-для-пользователей) |
| Админ / DevOps (установка) | [GUIDE.md §3–5, §9–14](GUIDE.md#3-установка-и-запуск) |
| Админ (SSH / Vault / env) | **[CONTAINER_ENV.md](CONTAINER_ENV.md)** |
| Разработчик Lens | [README.md](../../README.md) + [GUIDE.md §8](GUIDE.md#8-техническое-устройство) |

---

## Файлы конфигурации в корне репозитория

| Файл | Назначение |
| --- | --- |
| [`.env.example`](../../.env.example) | Шаблон всех переменных окружения |
| [`docker-compose.yml`](../../docker-compose.yml) | Базовый сервис + volume |
| [`docker-compose.override.example.yml`](../../docker-compose.override.example.yml) | Пример mount SSH + Vault |
| [`docker-compose.prod.example.yml`](../../docker-compose.prod.example.yml) | Offline-деплой готового образа |
| [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) | CI: tests, typecheck, docker build |

> **Важно:** не коммитьте `.env` и `docker-compose.override.yml` с секретами — они в `.gitignore`.

---

<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="48" height="48" /><br/>
  <sub>Ansible Lens · Visual control plane for Ansible</sub>
</p>

# sing-box-cascade

[![CI](https://github.com/abdulovia/sing-box-cascade/actions/workflows/ci.yml/badge.svg)](https://github.com/abdulovia/sing-box-cascade/actions/workflows/ci.yml)
[![Render and chain test](https://github.com/abdulovia/sing-box-cascade/actions/workflows/render.yml/badge.svg)](https://github.com/abdulovia/sing-box-cascade/actions/workflows/render.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![последний релиз](https://img.shields.io/github/v/release/abdulovia/sing-box-cascade)](https://github.com/abdulovia/sing-box-cascade/releases)

**Двуххоповый прокси-каскад** для сетей с цензурой, который разворачивается Ansible'ом за несколько команд, —
вместе с `pb`, **брокером доступа** на основе связки ключей macOS: вы и ваши AI-агенты работаете с серверами так,
что ни IP-адрес, ни пароль не попадают на экран, в аргументы командной строки или в лог.

Набор сделан под ситуацию «домашняя сеть в одной стране, сервисы принимают только другую». Домашние устройства
ходят **только** на входной VPS внутри страны; вход терминирует протокол, перешифровывает трафик и передаёт его
на выходной VPS за рубежом; со стороны дома выход не используется вовсе. В документации — пример с входом в
России и выходом в Казахстане; ему безразлично, какие страны будут вашими.

[English](README.md) · Термины — Reality, mux, нога A и нога B — в [docs/ru/architecture.md](docs/ru/architecture.md)

## Как это устроено

```
 Mac    ── sing-box: VLESS + Reality + sing-mux ──┐   нога A: несколько долгих TLS-соединений;
 iPhone ── AmneziaVPN: Reality + Vision,         │   резерв: Hysteria2 (UDP); WireGuard — дома
               WireGuard дома ───────────────────┤
                                               ▼
                       ┌──────────────┐   ┌──────────────┐
                       │   ENTRY-A    │   │   ENTRY-B    │    VPS внутри страны, у разных хостеров
                       └──────┬───────┘   └──────┬───────┘
                              │  нога B: Shadowsocks-2022 + mux
                              │  (резерв: Reality + mux)
                              └──────────────┬────────────┘
                                             ▼
                                       ┌──────────┐
                                       │   EXIT   │         VPS за рубежом: адрес, который видит интернет
                                       └────┬─────┘
                                            ▼
                           AI-сервисы, рабочие SaaS, всё остальное
```

Дизайн определили три факта (источники и замер — в [docs/ru/censorship-notes.md](docs/ru/censorship-notes.md)):

- **Провайдеры считают TLS-соединения.** Когда к одной точке прошло больше нескольких рукопожатий, провайдер
  на минуты перестаёт пропускать новые TLS-соединения к ней. Поэтому на каждой TCP-ноге — несколько долгих
  мультиплексированных соединений, а не рукопожатие на каждый поток браузера; и никто не проверяет вход «на
  всякий случай»: агент на Mac решает по ошибкам самого клиента и делает ровно одну пробу после паузы.
- **Вход перешифровывает.** Это не ретранслятор четвёртого уровня: на каждом хопе свой протокол, а WireGuard
  допускается только на внутренней ноге — на границе его распознаёт DPI.
- **Два входа у разных хостеров.** Волна блокировок по диапазонам одного хостера забирает один вход, а не весь
  каскад. Селекторы клиента следуют приоритету и возвращаются сами.

## Что внутри

| Часть | Где | Что делает |
|---|---|---|
| Брокер доступа | [`bin/pb`](bin/pb) | Алиасы в несекретном индексе, секреты в связке ключей macOS. `pb ssh`, `pb scp`, `pb rsync`, цепочки jump-хостов, `pb run` — секреты в окружении команды, `pb kv` — хранилище «ключ — значение», `pb rotate-pass`. Ничего не печатается. |
| Развёртывание | [`ansible/`](ansible/) | Роли входа, выхода и клиента на Mac: sing-box с закреплённой версией и контрольной суммой, ужесточённый systemd-юнит, ufw, ежедневное обновление списков правил. Секреты генерируются на управляющей машине и рендерятся на серверах — в репозитории их нет. |
| Агент | [`bin/cascade-agent`](bin/cascade-agent) | Держит на Mac приоритет Reality: ошибки клиента → другой вход → Hysteria2, одна проба после паузы, журнал soak-наблюдения, ручной выбор с истечением срока. |
| Проверки | [`ansible/roles/verify*`](ansible/roles), [`ansible/scripts/`](ansible/scripts) | Весь каскад на loopback без серверов, проверки V1–V10 на настоящих серверах, self-test Reality на loopback, живой тест WireGuard. |
| Скан утечек | [`ansible/scripts/leak_scan.py`](ansible/scripts/leak_scan.py) | Не даёт опубликовать секрет каскада, адрес сервера или слово из личного стоп-листа — ни в рабочем дереве, ни в одном коммите. |

## Попробовать без серверов

На Mac — управляющая машина кита это Mac. Ничего вашего не трогается: сервер не нужен, а одноразовые секреты
сухого прогона живут во временном файле под `/tmp`, не в вашей связке ключей.

```bash
git clone https://github.com/abdulovia/sing-box-cascade && cd sing-box-cascade
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # ansible-core и остальные инструменты
.venv/bin/ansible-galaxy collection install -r ansible/requirements.yml
brew install sing-box                          # или положите релиз sing-box в PATH
make test                                      # юнит-тесты: фейки, без сети, полминуты
make check                                     # каждый конфиг, отрендеренный с одноразовыми секретами, проходит `sing-box check`
make chain-test                                # весь каскад на loopback: около четырёх минут, нужен интернет
```

Каждая цель `make` сама берёт venv — активировать ничего не нужно. Хватит Python 3.9 или новее; подойдёт и тот,
что идёт с macOS. На Linux работает `make test`; для `make check` и `make chain-test` нужен macOS.

`make chain-test` поднимает на вашей машине пять процессов sing-box и настоящий агент и проверяет то, что в
эксплуатации проверить трудно: переход на второй вход, переключение на Hysteria2 при обрыве Reality и возврат,
ногу WireGuard и разделение DNS на входе.

## Развернуть своё

Понадобится:

- Mac как управляющая машина, с [Homebrew](https://brew.sh) и venv из раздела выше (`ansible-core` ≥ 2.15 ставится
  вместе с ним); OpenSSH ≥ 8.4 уже есть в системе;
- `sing-box` на этом Mac (`brew install sing-box`) и Command Line Tools Xcode — для QR-кодов телефона
  (`xcode-select --install`);
- два дешёвых VPS внутри страны у **разных** хостеров и один за рубежом (Ubuntu или Debian, root);
- Mac как клиент; для телефона — приложение AmneziaVPN.

```bash
./install.sh                                        # pb, pb-askpass, cascade-agent → ~/.local/bin, затем pb init
export PATH="$HOME/.local/bin:$PATH"                # добавьте эту строку в ~/.zshrc, если каталога нет в PATH
pb add entry-a                                      # спросит адрес и способ доступа; пароль при вводе не виден
pb add entry-b
pb add exit-1                                       # пока без --jump: адрес выхода сначала проверяется
pb ssh exit-1 'curl -s -o /dev/null -w "%{http_code}\n" https://api.openai.com/v1/models'   # 401 — хорошо, 403 — смените IP
pb set exit-1 jump entry-a
cp examples/cascade.yml .                           # ваша топология, игнорируется git
cp ansible/inventory/hosts.example.ini ansible/inventory/hosts.ini
make secrets && make exit && make entry && make client
make client-start                                   # первое развёртывание; после каждого следующего изменения: make client-reload
make verify && make verify-failover && make verify-hy2
```

Порядок важен; после `make exit` выход принимает SSH только с адресов входов (сверьте их один раз до этого); адрес
выхода проверяется заранее, до какой-либо настройки. Пошаговое руководство со всеми причинами —
[docs/ru/deploy.md](docs/ru/deploy.md).

## Модель безопасности в пяти строках

- Ключи, пароли и UUID лежат в связке ключей macOS (`pb kv`), там же — адреса серверов. В репозитории только
  шаблоны и примеры; ваш inventory и топология игнорируются git.
- Адреса **и порты всех ног** — секреты: вместе с хостерами и датами они позволяют найти и прощупать рабочие
  серверы.
- `pb` их не печатает: ssh запускается с временным конфигом, его stderr чистится; собственные команды кита
  передают секреты через stdin и окружение, а не через аргументы командной строки.
- `make leak-scan` сверяет рабочее дерево и всю историю git с настоящими секретами и личным стоп-листом, который
  хранится вне репозитория.
- Что это защищает, что нет и как работать AI-агентам: [docs/ru/threat-model.md](docs/ru/threat-model.md).

## Документация

| | Русский | English |
|---|---|---|
| Брокер доступа `pb` | [docs/ru/pb.md](docs/ru/pb.md) | [docs/pb.md](docs/pb.md) |
| Архитектура каскада | [docs/ru/architecture.md](docs/ru/architecture.md) | [docs/architecture.md](docs/architecture.md) |
| Развёртывание, телефон, замена серверов | [docs/ru/deploy.md](docs/ru/deploy.md) | [docs/deploy.md](docs/deploy.md) |
| Проверки и soak-наблюдение | [docs/ru/verification.md](docs/ru/verification.md) | [docs/verification.md](docs/verification.md) |
| Модель угроз и правила | [docs/ru/threat-model.md](docs/ru/threat-model.md) | [docs/threat-model.md](docs/threat-model.md) |
| Что известно о блокировках | [docs/ru/censorship-notes.md](docs/ru/censorship-notes.md) | [docs/censorship-notes.md](docs/censorship-notes.md) |
| Реестр архитектурных решений | [docs/ru/decisions/](docs/ru/decisions/) | [docs/decisions/](docs/decisions/) |
| Политика безопасности | | [SECURITY.md](SECURITY.md) |
| Журнал изменений | | [CHANGELOG.md](CHANGELOG.md) |
| Участие в разработке | | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Вопросы, ошибки, идеи

Заведите [issue](https://github.com/abdulovia/sing-box-cascade/issues) — есть шаблоны для сообщения об ошибке и
для предложения. Проблема безопасности — только через [SECURITY.md](SECURITY.md), не через публичный issue.

## Структура репозитория

```
bin/pb, bin/pb-askpass, bin/cascade-agent   три скрипта (только stdlib Python 3.9, без зависимостей)
ansible/site.yml, ansible/roles/            вход, выход, клиент, проверки, факты, базовая настройка
ansible/group_vars/all.yml                  все несекретные параметры — с причиной рядом
ansible/scripts/                            тест цепочки, self-test Reality, тест WireGuard, генератор секретов, скан утечек
examples/cascade.yml                        ваша топология: входы, выход, устройства
ansible/inventory/hosts.example.ini         ваш inventory: какой алиас — вход, какой — выход
tests/                                      юнит-тесты с фейковой связкой ключей и фейковым ssh
Makefile                                    `make help` выводит список целей
```

## Состояние и ограничения

- `0.x`: один разработчик, небольшая поверхность. Кит разворачивался целиком и работал в реальном использовании,
  но сейчас он нигде не запущен — отчёты о новых развёртываниях особенно ценны. До `1.0` интерфейсы могут
  меняться.
- Управляющая машина — Mac: `pb` построен на связке ключей macOS. Серверы — Ubuntu/Debian. Бэкенд для Secret
  Service в Linux пока не сделан.
- Факты о блокировках быстро устаревают: каждый такой факт в документации снабжён источником и датой —
  перепроверяйте, прежде чем на него опираться.
- Не юридическая консультация. Выясните, что закон вашей страны говорит о таких инструментах; авторы не несут
  ответственности и не дают гарантий (MIT). Проект не связан ни с одним хостинг-провайдером, с SagerNet, с
  AmneziaVPN и ни с одним поставщиком AI-сервисов.

## Лицензия

[MIT](LICENSE)

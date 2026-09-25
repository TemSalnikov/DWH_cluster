# Локальные имена DWH для конечных пользователей
#
# Цель: http://192.168.14.225:8085 → http://airflow.works.altayvitamin.ru
# без перезапуска docker-compose_af.yml / docker-compose_cluster.yml
# и без смены DNS на .225 / .226 (Airflow не трогаем).
#
# Архитектура:
#   ваш DNS-сервер (уже есть)  — A-записи из dnsmasq/dwh.hosts
#   192.168.14.225             — только nginx :80 → localhost:<порт>
#   192.168.14.226             — только nginx :80 → localhost:<порт>
#
# Docker-dnsmasq в этом репозитории больше нет.

## Карта URL (HTTP, порт 80)

### Машина 192.168.14.225 (`docker-compose_af.yml`)

| Было | Стало |
|------|--------|
| `http://192.168.14.225:8085` | http://airflow.works.altayvitamin.ru |
| `http://192.168.14.225:5555` | http://flower.works.altayvitamin.ru |
| `http://192.168.14.225:3000` | http://grafana.works.altayvitamin.ru |
| `http://192.168.14.225:9090` | http://prometheus.works.altayvitamin.ru |
| `http://192.168.14.225:8099` | http://export.works.altayvitamin.ru |
| `http://192.168.14.225:8088` | http://superset2.works.altayvitamin.ru |
| `http://192.168.14.225:9102` | http://statsd.works.altayvitamin.ru |

### Машина 192.168.14.226 (`docker-compose_cluster.yml`)

| Было | Стало |
|------|--------|
| `http://192.168.14.226:8123` | http://clickhouse.works.altayvitamin.ru |
| `http://192.168.14.226:8080` | http://kafka-ui.works.altayvitamin.ru |
| `http://192.168.14.226:8088` | http://superset.works.altayvitamin.ru |

Список A-записей — эталон в `dnsmasq/dwh.hosts` (включая TCP-имена).

## TCP / не-HTTP (имя + порт, nginx не нужен)

| Сервис | Адрес для клиентов |
|--------|-------------------|
| Postgres | `postgres.works.altayvitamin.ru:5432` |
| Redis | `redis.works.altayvitamin.ru:6379` |
| Kafka brokers | `kafka1.works.altayvitamin.ru:9091`, `kafka2…:9092`, `kafka3…:9093` |
| ClickHouse native | `clickhouse.works.altayvitamin.ru:9001` |
| ClickHouse metrics | `clickhouse-metrics.works.altayvitamin.ru:9363` |
| StatsD UDP | `statsd.works.altayvitamin.ru:9125` |

### Почему нет отдельных имён `*-native` в DNS/nginx

Native ClickHouse — бинарный TCP, не HTTP. Используйте
`clickhouse.works.altayvitamin.ru:9001`. HTTP без порта:
`http://clickhouse.works.altayvitamin.ru` (→ `:8123` через nginx).

---

## 0. Предварительно

- На `.225` и `.226` свободен порт **80**.
- На `.225` / `.226` **не** меняйте `systemd-resolved` / `/etc/resolv.conf`.
- Стеки Airflow / CH / Kafka **не останавливайте**.
- Если раньше поднимали Docker-dnsmasq — удалите контейнер:

```bash
docker rm -f dwh-dnsmasq 2>/dev/null || true
```

```bash
# на .225 и .226
ss -lntup | grep ':80 '
```

---

## 1. DNS (ваш существующий сервер)

Docker DNS не используется. Внесите A-записи из файла:

`local_gateway/dnsmasq/dwh.hosts`

Формат: `IP  FQDN` → на DNS-сервере создайте A-запись `FQDN → IP`.

Проверка с клиента (подставьте IP вашего DNS):

```bash
dig @DNS_IP airflow.works.altayvitamin.ru +short
# → 192.168.14.225

dig @DNS_IP kafka-ui.works.altayvitamin.ru +short
# → 192.168.14.226
```

Пользователям: DNS = ваш сервер. На `.225`/`.226` DNS ради пользователей не меняйте.

---

## 2. nginx на 192.168.14.225

```bash
cd /path/to/ch_kafka_af_superset/local_gateway
docker compose -f docker-compose.gateway-225.yml up -d
docker logs dwh-nginx-gateway-225 --tail 50
```

```bash
curl -sI -H 'Host: airflow.works.altayvitamin.ru' http://127.0.0.1/ | head
curl -sI -H 'Host: grafana.works.altayvitamin.ru' http://127.0.0.1/ | head
```

---

## 3. nginx на 192.168.14.226

```bash
cd /path/to/ch_kafka_af_superset/local_gateway
docker compose -f docker-compose.gateway-226.yml up -d
docker logs dwh-nginx-gateway-226 --tail 50
```

```bash
curl -sI -H 'Host: kafka-ui.works.altayvitamin.ru' http://127.0.0.1/ | head
curl -sI -H 'Host: clickhouse.works.altayvitamin.ru' http://127.0.0.1/ | head
```

---

## 4. Проверка end-to-end

```bash
curl -sI http://airflow.works.altayvitamin.ru | head
curl -sI http://grafana.works.altayvitamin.ru | head
curl -sI http://export.works.altayvitamin.ru | head
curl -sI http://kafka-ui.works.altayvitamin.ru | head
curl -sI http://superset.works.altayvitamin.ru | head
curl -sI http://clickhouse.works.altayvitamin.ru/ping
```

Airflow на `.225` не должен пострадать:

```bash
docker exec ch_kafka_af_superset-airflow-worker-1 getent hosts markirovka.crpt.ru
```

---

## 5. Обновление

1. Правите `dnsmasq/dwh.hosts` → переносите изменения на ваш DNS-сервер.
2. После правок nginx:

```bash
docker compose -f docker-compose.gateway-225.yml up -d --force-recreate
docker compose -f docker-compose.gateway-226.yml up -d --force-recreate
```

---

## 6. Остановка nginx (стеки DWH не затрагиваются)

```bash
docker compose -f docker-compose.gateway-225.yml down
docker compose -f docker-compose.gateway-226.yml down
```

---

## Файлы

```
local_gateway/
  README.md
  docker-compose.gateway-225.yml   # nginx — .225
  docker-compose.gateway-226.yml   # nginx — .226
  dnsmasq/
    dwh.hosts                      # эталон A-записей для вашего DNS
  nginx/
    nginx-225.conf
    nginx-226.conf
```

## Важно

- DNS — только ваш внешний сервер; в репозитории Docker-dnsmasq нет.
- `.225`/`.226` — только nginx. Airflow/Docker DNS не трогаем.
- Старые URL `IP:порт` продолжают работать.

# VectorGuard — Observability (Prometheus + Grafana)

VectorGuard `/metrics` endpoint orqali Prometheus formatida metrikalar beradi. Ular
Grafana'da vizualizatsiya qilinadi (dashboard: `docs/grafana/vectorguard-dashboard.json`).

## 1. Metrikalar (`GET /metrics`)

| Metrika | Turi | Nima |
|---|---|---|
| `vectorguard_join_requests_total{result}` | counter | approved / declined / pending / timeout |
| `vectorguard_verify_total{result}` | counter | success / too_fast / rate_limited / not_found |
| `vectorguard_slide_ms` | histogram | slider tortish vaqti (ms) |
| `vectorguard_kicks_total` | counter | timeout kick |
| `vectorguard_active_groups` | gauge | bot faol guruhlar |
| `vectorguard_flood_mutes_total` | counter | anti-flood mute |
| `vectorguard_mod_actions_total{action}` | counter | ban/mute/kick/warn/... |
| `vectorguard_members_left_total` | counter | guruhdan chiqqanlar |
| `vectorguard_tg_retries_total{method}` | counter | Telegram API retry |
| `vectorguard_circuit_opens_total{bot_id}` | counter | circuit breaker ochilishi |

## 2. Prometheus scrape sozlamasi

`prometheus.yml` ga qo'shing (bot lokal 8001-portda, yoki tunnel orqali):

```yaml
scrape_configs:
  - job_name: vectorguard
    scrape_interval: 30s
    metrics_path: /metrics
    static_configs:
      - targets: ["127.0.0.1:8001"]   # yoki guard.bugvector.uz (auth qo'shing)
```

> Eslatma: `/metrics` hozir ochiq. Tunnel orqali ochsangiz, Cloudflare Access yoki
> IP-cheklov qo'ying (metrikalar maxfiy emas, lekin ochiq qoldirmaslik yaxshi).

## 3. Grafana import

1. Grafana → **Connections → Data sources** → Prometheus qo'shing (URL: Prometheus manzili).
2. **Dashboards → New → Import** → `docs/grafana/vectorguard-dashboard.json` yuklang.
3. Prompt bo'lganda `DS_PROMETHEUS` uchun Prometheus datasource'ni tanlang.

Panellar: Active groups · Bots stopped · Captcha conversion % · Flood mutes ·
Join/Verify rate · Member dynamics (join vs leave) · Moderation actions · Slider p50/p90/p99 ·
Resilience (retries/circuit).

## 4. Bot ichidagi tez ko'rish

Grafana'siz ham: guruhda **/stats** — kengaytirilgan statistika (konversiya, to'xtatilgan
bot, o'rtacha slider, 7 kunlik kirish, moderatsiya harakatlari). Har hafta guruh egasiga
avtomatik **digest** DM yuboriladi (`DIGEST_ENABLED`, `DIGEST_INTERVAL_DAYS`).

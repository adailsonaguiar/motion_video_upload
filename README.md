# Frigate → Cloudflare R2

Container Python que faz polling na API do Frigate, filtra eventos de `person`
finalizados e com clipe, baixa o clipe e envia para o Cloudflare R2, com chave
organizada por câmera e data. Um arquivo de estado em volume Docker garante que
nada seja enviado duas vezes.

> **Importante:** este projeto assume que o Frigate roda **no mesmo servidor** e
> é acessado pela porta interna `5000` (sem autenticação), entrando na rede
> Docker `frigate_default`. A porta `8971` (HTTPS, com login) **não** é usada.

## Como funciona

```
┌───────────────┐   GET /api/events (interno)   ┌──────────────────┐
│   container    │ ───────────────────────────▶ │   Frigate (local) │
│  (Python+boto3)│ ◀─────────────────────────── │   frigate_old:5000│
└──────┬────────┘   GET /api/events/<id>/clip.mp4└──────────────────┘
       │  upload (API S3)
       ▼
┌───────────────┐
│  R2 bucket    │   chave: <camera>/<YYYY-MM-DD>/<event_id>.mp4
└───────────────┘
```

A cada `POLL_INTERVAL` segundos:

1. Lista eventos com `labels`, `has_clip=1`, `in_progress=0` e `after` retroativo
   (`FRIGATE_LOOKBACK`).
2. Descarta eventos em andamento (sem `end_time`) e já enviados (`state.json`).
3. Baixa o clipe para um arquivo temporário.
4. Envia para o R2 na chave `<camera>/<data_do_evento>/<event_id>.mp4`.
5. Marca como enviado **somente após** o upload bem-sucedido (gravação atômica).
6. Em caso de falha, o evento não é marcado e é tentado de novo no próximo ciclo.

## Pré-requisitos

- Docker e docker-compose no mesmo servidor do Frigate.
- No Cloudflare R2: bucket privado, um token de API (escopo só nesse bucket) e
  uma *lifecycle rule* de 7 dias (o container **não** apaga nada; a expiração é
  responsabilidade do bucket).

## Configuração

```bash
cp .env.example .env
# edite o .env com as credenciais do R2
```

Variáveis principais (todas têm default em `app/config.py`):

| Variável | Default | Descrição |
|---|---|---|
| `FRIGATE_URL` | `http://frigate_old:5000` | URL interna do Frigate |
| `LABELS` | `person` | Rótulos a sincronizar (vírgula) |
| `POLL_INTERVAL` | `60` | Intervalo de polling (segundos) |
| `FRIGATE_LOOKBACK` | `3600` | Janela retroativa de busca (segundos) |
| `FRIGATE_LIMIT` | `500` | Máximo de eventos por busca |
| `R2_ENDPOINT_URL` | — | `https://<account_id>.r2.cloudflarestorage.com` |
| `R2_ACCESS_KEY_ID` | — | Chave da API (escopo só no bucket) |
| `R2_SECRET_ACCESS_KEY` | — | Segredo da API |
| `R2_BUCKET` | — | Nome do bucket |
| `R2_REGION` | `auto` | Obrigatório `auto` para R2 |
| `STATE_FILE` | `/data/state.json` | Arquivo de estado |
| `TZ` | `America/Araguaina` | Fuso para agrupar por dia |

## Executar

```bash
docker compose up -d --build
docker compose logs -f
```

O log é JSON estruturado, uma linha por evento.

## Estrutura

```
app/
├── main.py      # loop principal
├── config.py    # variáveis de ambiente
├── frigate.py   # listar eventos e baixar clipe
├── r2.py        # cliente S3 → R2
└── state.py     # estado persistente (JSON atômico)
```

## Teste real

1. Dispare um evento de `person` (ex.: passe em frente à câmera).
2. Acompanhe `docker compose logs -f` — deve aparecer `"msg": "enviado"`.
3. Confirme o objeto no R2 em `<camera>/<data>/<event_id>.mp4` (o bucket é
   privado; use o painel do Cloudflare ou a API).

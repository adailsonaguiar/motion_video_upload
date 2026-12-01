# Plano — Sincronizador Frigate → Cloudflare R2

## 1. Visão geral

Um container Python que roda em loop (polling a cada ~60s), consulta a API do
Frigate, filtra eventos de `person` já finalizados e com clipe, baixa o clipe e
envia para o R2 com uma chave organizada por câmera e data. Um arquivo de estado
em volume Docker garante que nada seja enviado duas vezes, e a expiração fica por
conta de uma *lifecycle rule* no próprio bucket.

> **Observação sobre autenticação:** o Frigate roda em **outra máquina (LAN)**,
> então não dá para usar o `http://frigate:5000` interno (que dispensa login).
> O acesso será feito em `http://<IP_DO_FRIGATE>:8971`, autenticando com
> **usuário/senha → JWT** via `/api/login`.

```
┌───────────────┐   GET /api/login (JWT)   ┌──────────────────┐
│   container   │ ───────────────────────▶ │  Frigate (LAN)    │
│  (Python+boto3)│ ◀─────────────────────── │  :8971 (com auth) │
└──────┬────────┘   GET /api/events        └──────────────────┘
       │  GET /api/events/<id>/clip.mp4
       ▼
┌───────────────┐  upload (API S3)   ┌────────────────┐
│  R2 bucket    │ ◀───────────────── │  estado.json    │ (volume Docker)
│  privado      │                    └────────────────┘
└───────────────┘
```

## 2. Estrutura de arquivos

```
motion_video_upload/
├── app/
│   ├── __init__.py
│   ├── main.py        # loop principal (orquestra tudo)
│   ├── config.py      # lê variáveis de ambiente
│   ├── frigate.py     # login, listar eventos, baixar clipe
│   ├── r2.py          # cliente S3 (boto3) → R2
│   └── state.py       # estado persistente (JSON atômico)
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```

Modular, mas com módulos pequenos (~30–50 linhas cada).

## 3. Fluxo do loop (a cada `POLL_INTERVAL` segundos)

1. **Login** — `POST /api/login` com usuário/senha → guarda o JWT. Se uma chamada
   retornar `401`, refaz o login automaticamente.
2. **Listar eventos** — `GET /api/events?labels=person&has_clip=1&include_thumbnails=0&after=<janela>`.
3. **Filtrar** — descarta eventos:
   - ainda **em andamento** (sem `end_time`);
   - **já enviados** (presentes no `estado.json`).
4. **Baixar o clipe** — `GET /api/events/<id>/clip.mp4` (com Bearer token),
   gravando num arquivo temporário local.
5. **Enviar ao R2** — via `boto3`, chave no formato `<camera>/<YYYY-MM-DD>/<event_id>.mp4`.
6. **Marcar como enviado** — só **depois** do upload bem-sucedido. Gravação
   atômica (temp + rename) para não corromper o estado.
7. **Falhou?** Deixa sem marcar → o evento é tentado de novo no próximo ciclo
   (retry natural). Log estruturado para o `docker logs`.

## 4. Decisões técnicas

| Tópico | Decisão |
|---|---|
| Acesso Frigate | `http://<IP>:8971` na LAN, com auth |
| Auth | `/api/login` → JWT (Bearer), re-login em 401 |
| Filtro | `label=person`, `has_clip=1`, `end_time` presente |
| Janela de busca | `after = agora − overlap` (≈2× intervalo) para não perder eventos no limite entre polls |
| Deduplicação | `estado.json` num volume Docker; ID só entra após sucesso |
| Chave R2 | `<camera>/<data_do_evento>/<id>.mp4` (data do **evento**, não do upload) |
| Retry | Falha → tenta no próximo ciclo; log do erro |
| Segredos | `.env` / variáveis de ambiente, nunca no código |
| Retenção | *Lifecycle rule* no bucket R2 (7 dias); container não apaga nada |
| Bucket | Privado, chave de API restrita só a esse bucket |

## 5. Configuração (variáveis de ambiente)

```
FRIGATE_URL=http://192.168.1.XX:8971
FRIGATE_USERNAME=...
FRIGATE_PASSWORD=...
R2_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com
R2_ACCESS_KEY_ID=...
R2_SECRET_ACCESS_KEY=...
R2_BUCKET=...
POLL_INTERVAL=60
LABELS=person
STATE_FILE=/data/state.json
```

Detalhe do boto3 com R2: `region_name='auto'` é obrigatório.

## 6. Passos de implementação (ordem)

1. **R2 no Cloudflare** — criar bucket privado, gerar token de API (escopo só
   nesse bucket), criar a *lifecycle rule* de 7 dias e (opcional) o alerta de uso
   dos 10 GB.
2. **`app/`** — `config.py`, `state.py`, `frigate.py`, `r2.py`, `main.py`.
3. **`requirements.txt`** — `requests` e `boto3`.
4. **`Dockerfile`** — `python:3.12-slim`, sem precisar de rede do Frigate (só
   saída de rede + volume para o estado).
5. **`docker-compose.yml`** — serviço com `env_file: .env` e volume `./state:/data`.
6. **`.env.example` + `README.md`**.
7. **Teste real** — disparar um evento de `person`, acompanhar o log e confirmar o
   objeto no R2 (privado).

## 7. O que é necessário para testar

- IP e porta do Frigate na LAN (ex.: `192.168.1.50:8971`).
- Um usuário/senha do Frigate (ideal: usuário dedicado, não o admin).
- `account_id` do R2, nome do bucket e o par de chaves da API.

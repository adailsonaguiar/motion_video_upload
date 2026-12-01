"""Interação com a API do Frigate (porta interna 5000, sem autenticação)."""

import time

import requests


def list_events(base_url: str, labels: list[str], lookback: int, limit: int) -> list[dict]:
    """Lista eventos finalizados, com clipe, dentro da janela retroativa.

    `after` no Frigate filtra por `start_time`; a janela (`lookback`) precisa
    ser generosa o bastante para não perder eventos longos que terminaram agora.
    `in_progress=0` garante que só vêm eventos já encerrados (com `end_time`).
    """
    params = {
        "labels": ",".join(labels),
        "has_clip": 1,
        "include_thumbnails": 0,
        "in_progress": 0,
        "after": int(time.time() - lookback),
        "limit": limit,
    }
    resp = requests.get(f"{base_url}/api/events", params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def download_clip(base_url: str, event_id: str, dest_path: str) -> None:
    """Baixa o clipe do evento para `dest_path` (streaming para disco)."""
    url = f"{base_url}/api/events/{event_id}/clip.mp4"
    with requests.get(url, stream=True, timeout=(30, 600)) as resp:
        resp.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=256 * 1024):
                if chunk:
                    f.write(chunk)

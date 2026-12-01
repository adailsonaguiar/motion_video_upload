"""Leitura e validação das variáveis de ambiente."""

import os
from dataclasses import dataclass


@dataclass
class Config:
    frigate_url: str
    labels: list[str]
    poll_interval: int
    lookback: int
    limit: int
    r2_endpoint_url: str
    r2_access_key_id: str
    r2_secret_access_key: str
    r2_bucket: str
    r2_region: str
    state_file: str
    tz: str


def _as_int(value: str | None, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def load_config() -> Config:
    labels = [
        x.strip() for x in os.getenv("LABELS", "person").split(",") if x.strip()
    ]
    return Config(
        frigate_url=os.getenv("FRIGATE_URL", "http://frigate_old:5000").rstrip("/"),
        labels=labels,
        poll_interval=_as_int(os.getenv("POLL_INTERVAL"), 60),
        lookback=_as_int(os.getenv("FRIGATE_LOOKBACK"), 3600),
        limit=_as_int(os.getenv("FRIGATE_LIMIT"), 500),
        r2_endpoint_url=os.getenv("R2_ENDPOINT_URL", "").rstrip("/"),
        r2_access_key_id=os.getenv("R2_ACCESS_KEY_ID", ""),
        r2_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY", ""),
        r2_bucket=os.getenv("R2_BUCKET", ""),
        r2_region=os.getenv("R2_REGION", "auto"),
        state_file=os.getenv("STATE_FILE", "/data/state.json"),
        tz=os.getenv("TZ", "UTC"),
    )


def validate(cfg: Config) -> list[str]:
    """Retorna a lista de problemas de configuração (vazia se tudo ok)."""
    problems: list[str] = []
    if not cfg.r2_endpoint_url:
        problems.append("R2_ENDPOINT_URL não definido")
    if not cfg.r2_access_key_id:
        problems.append("R2_ACCESS_KEY_ID não definido")
    if not cfg.r2_secret_access_key:
        problems.append("R2_SECRET_ACCESS_KEY não definido")
    if not cfg.r2_bucket:
        problems.append("R2_BUCKET não definido")
    return problems

"""Loop principal: orquestra login, listagem, download, upload e estado."""

import json
import logging
import os
import sys
import tempfile
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config, frigate, r2, state

LOG = logging.getLogger("sync")

# Chaves do LogRecord que não são campos de negócio.
_RESERVED = {
    "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
    "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
    "created", "msecs", "relativeCreated", "thread", "threadName",
    "processName", "process", "taskName", "message", "asctime",
}


class JsonFormatter(logging.Formatter):
    """Log estruturado em JSON para facilitar leitura no `docker logs`."""

    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "level": record.levelname,
            "msg": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                data[key] = value
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False, default=str)


def setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)


def build_key(camera: str, start_time: float, tz_name: str, event_id: str) -> str:
    """Chave R2 no formato <camera>/<YYYY-MM-DD>/<event_id>.mp4.

    A data é a do evento (start_time), convertida para o fuso configurado.
    """
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    date_str = datetime.fromtimestamp(float(start_time), tz=tz).strftime("%Y-%m-%d")
    return f"{camera}/{date_str}/{event_id}.mp4"


def main() -> None:
    setup_logging()

    cfg = config.load_config()
    problems = config.validate(cfg)
    if problems:
        for p in problems:
            LOG.error("configuração inválida", extra={"problema": p})
        LOG.error("verifique o arquivo .env e reinicie o container")
        sys.exit(1)

    st = state.State(cfg.state_file)
    client = r2.build_client(
        cfg.r2_endpoint_url,
        cfg.r2_access_key_id,
        cfg.r2_secret_access_key,
        cfg.r2_region,
    )

    LOG.info(
        "sincronizador iniciado",
        extra={
            "frigate": cfg.frigate_url,
            "bucket": cfg.r2_bucket,
            "labels": cfg.labels,
            "interval": cfg.poll_interval,
            "lookback": cfg.lookback,
            "tz": cfg.tz,
        },
    )

    while True:
        try:
            events = frigate.list_events(
                cfg.frigate_url, cfg.labels, cfg.lookback, cfg.limit
            )
            novos = [
                e
                for e in events
                if e.get("end_time") and not st.contains(e["id"])
            ]
            LOG.info(
                "eventos encontrados",
                extra={"total": len(events), "novos": len(novos)},
            )

            for e in novos:
                event_id = e["id"]
                camera = e.get("camera", "unknown")
                start_time = e.get("start_time", time.time())
                tmp_path: str | None = None
                try:
                    key = build_key(camera, start_time, cfg.tz, event_id)
                    fd, tmp_path = tempfile.mkstemp(suffix=".mp4", prefix="clip_")
                    os.close(fd)

                    frigate.download_clip(cfg.frigate_url, event_id, tmp_path)
                    r2.upload_file(client, cfg.r2_bucket, key, tmp_path)
                    st.mark_sent(event_id, time.time())

                    LOG.info(
                        "enviado",
                        extra={"event_id": event_id, "camera": camera, "key": key},
                    )
                except Exception:
                    LOG.exception(
                        "falha ao processar evento",
                        extra={"event_id": event_id, "camera": camera},
                    )
                finally:
                    if tmp_path:
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass
        except Exception:
            LOG.exception("falha no ciclo")

        time.sleep(cfg.poll_interval)


if __name__ == "__main__":
    main()

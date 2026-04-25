"""Observability Platform — entry point.

Usage:
    python main.py                          # uses config/config.yaml
    python main.py --config path/to/config  # custom config
    uvicorn main:app --reload               # hot-reload for development
"""
from __future__ import annotations

import argparse

import uvicorn

from src.api.app import create_app
from src.utils.config_loader import load_config, load_clusters, load_mcp_config
from src.utils.logger import configure_logging, get_logger


def build_app(config_path: str = "config/config.yaml"):
    cfg = load_config(config_path)
    configure_logging(cfg.app.log_level)

    # In mock mode, cluster/MCP config values are not used — pass None safely.
    if cfg.mock_mode:
        return create_app(cfg, clusters_cfg=None, mcp_cfg=None)

    clusters_cfg = load_clusters(cfg.clusters_config_file)
    mcp_cfg = load_mcp_config(cfg.mcp_config_file)
    return create_app(cfg, clusters_cfg, mcp_cfg)


# Module-level app for `uvicorn main:app`
app = build_app()


def main() -> None:
    parser = argparse.ArgumentParser(description="Observability Platform")
    parser.add_argument("--config", default="config/config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)
    configure_logging(cfg.app.log_level)
    log = get_logger("main")
    log.info("starting", host=cfg.app.host, port=cfg.app.port, mock=cfg.mock_mode)

    uvicorn.run(
        "main:app",
        host=cfg.app.host,
        port=cfg.app.port,
        log_level=cfg.app.log_level.lower(),
        reload=False,
    )


if __name__ == "__main__":
    main()

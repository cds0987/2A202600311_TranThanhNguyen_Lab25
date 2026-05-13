"""Run chaos twice (no-cache vs cache) and save both metrics files."""
from __future__ import annotations

import json
from pathlib import Path

from reliability_lab.chaos import load_queries, run_simulation
from reliability_lab.config import load_config


def main() -> None:
    cfg = load_config("configs/default.yaml")
    queries = load_queries()

    cfg.cache.enabled = False
    m_no = run_simulation(cfg, queries)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/metrics_no_cache.json").write_text(
        json.dumps(m_no.to_report_dict(), indent=2, ensure_ascii=False)
    )
    print("wrote reports/metrics_no_cache.json")

    cfg.cache.enabled = True
    m_yes = run_simulation(cfg, queries)
    Path("reports/metrics_with_cache.json").write_text(
        json.dumps(m_yes.to_report_dict(), indent=2, ensure_ascii=False)
    )
    print("wrote reports/metrics_with_cache.json")


if __name__ == "__main__":
    main()

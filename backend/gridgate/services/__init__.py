"""GridGate analytics services.

Re-exports functions from the main services module (services.py -> services_legacy.py)
plus new analytics services.
"""

# Re-export from original services module for backward compatibility
# The original services.py content is now at the parent level
from gridgate.services_legacy import (
    audit,
    capital_at_risk,
    clear_lbnl_data,
    create_all_for_tests,
    default_milestones,
    diff_assumptions,
    latest_run,
    LBNL_DATA_FILE,
    load_demo,
    load_lbnl_data,
    overview,
    project_row,
    reset_demo,
    run_and_store,
    STAGE_INDEX,
    STAGE_LABEL,
    to_jsonable,
    DEFAULT_STAGES,
)

# New analytics services
from .queue_analytics import (
    queue_summary,
    queue_trends,
    regional_capacity,
    technology_mix,
    market_comparison,
)

__all__ = [
    # Legacy services
    "audit",
    "capital_at_risk",
    "clear_lbnl_data",
    "create_all_for_tests",
    "default_milestones",
    "diff_assumptions",
    "latest_run",
    "LBNL_DATA_FILE",
    "load_demo",
    "load_lbnl_data",
    "overview",
    "project_row",
    "reset_demo",
    "run_and_store",
    "STAGE_INDEX",
    "STAGE_LABEL",
    "to_jsonable",
    "DEFAULT_STAGES",
    # New analytics services
    "queue_summary",
    "queue_trends",
    "regional_capacity",
    "technology_mix",
    "market_comparison",
]

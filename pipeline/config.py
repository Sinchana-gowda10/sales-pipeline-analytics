"""Central configuration: paths, picklists, stage metadata and thresholds."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = PROJECT_ROOT / "sql"

COMPANY = "Northwind Advisory"
DISTRIBUTION_TO = "sales-leadership@northwind.example"

# Salesforce-style stage picklist, in funnel order, with default probability
# and forecast category (mirrors Setup > Opportunity Stages).
STAGES = [
    "Prospecting",
    "Qualification",
    "Needs Analysis",
    "Proposal/Price Quote",
    "Negotiation/Review",
    "Closed Won",
    "Closed Lost",
]
OPEN_STAGES = STAGES[:5]
STAGE_ORDER = {s: i for i, s in enumerate(STAGES)}
STAGE_PROBABILITY = {
    "Prospecting": 10,
    "Qualification": 20,
    "Needs Analysis": 40,
    "Proposal/Price Quote": 60,
    "Negotiation/Review": 80,
    "Closed Won": 100,
    "Closed Lost": 0,
}
STAGE_FORECAST = {
    "Prospecting": "Pipeline",
    "Qualification": "Pipeline",
    "Needs Analysis": "Best Case",
    "Proposal/Price Quote": "Best Case",
    "Negotiation/Review": "Commit",
    "Closed Won": "Closed",
    "Closed Lost": "Omitted",
}
LEAD_SOURCES = [
    "Web",
    "Phone Inquiry",
    "Partner Referral",
    "Employee Referral",
    "Trade Show",
    "Advertisement",
    "Purchased List",
    "Other",
]
OPP_TYPES = ["New Customer", "Existing Customer - Upgrade", "Existing Customer - Replacement"]
INDUSTRIES = [
    "Banking",
    "Insurance",
    "Healthcare",
    "Manufacturing",
    "Retail",
    "Technology",
    "Energy",
    "Telecommunications",
    "Education",
    "Government",
    "Transportation",
    "Media",
]
REGIONS = ["NA", "EMEA", "APAC", "LATAM"]
PURSUIT_STATUSES = ["Not Started", "In Progress", "Submitted", "Won", "Lost", "No Bid"]
BID_DECISIONS = ["Bid", "No Bid", "Pending"]

# Data-quality / reconciliation thresholds
STALE_DAYS = 60
COVERAGE_TARGET = 3.0
QUARANTINE_WARN_PCT = 3.0  # % of raw opportunity rows quarantined -> WARN
QUARANTINE_FAIL_PCT = 5.0  # -> FAIL
QUOTA_UNMATCHED_WARN_PCT = 1.0  # % of closed-won amount with no quota row -> WARN
QUOTA_UNMATCHED_FAIL_PCT = 5.0
BRIDGE_TOLERANCE = 0.01  # currency units
ANOMALY_Z = 2.0


@dataclass
class Paths:
    """All input/output locations; tests point these at a temp folder."""

    root: Path = PROJECT_ROOT
    raw: Path = field(default=None)  # type: ignore[assignment]
    out: Path = field(default=None)  # type: ignore[assignment]
    tableau: Path = field(default=None)  # type: ignore[assignment]
    site: Path = field(default=None)  # type: ignore[assignment]

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.raw = Path(self.raw) if self.raw else self.root / "data" / "raw"
        self.out = Path(self.out) if self.out else self.root / "outputs"
        self.tableau = Path(self.tableau) if self.tableau else self.root / "tableau"
        self.site = Path(self.site) if self.site else self.root / "site"

    def snapshots(self) -> list[str]:
        if not self.raw.exists():
            return []
        return sorted(p.name for p in self.raw.iterdir() if p.is_dir() and (p / "Opportunity.csv").exists())

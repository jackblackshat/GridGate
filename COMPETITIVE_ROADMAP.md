# GridGate Competitive Feature Roadmap

## Executive Summary

This roadmap addresses feature gaps identified through competitive analysis against Wood Mackenzie, Aurora Energy Research, Enverus, S&P Global, LevelTen Energy, GridStatus.io, and Bloomberg NEF. Priority is given to high-impact features that differentiate GridGate while maintaining its local-first, open-source philosophy.

---

## Priority 1: Interactive Map Visualization (High Impact)

### What Competitors Have
- **Wood Mackenzie**: Interactive maps showing interconnection queues by ISO, transmission constraints, congestion heatmaps
- **Enverus**: Geospatial layer with pipeline routes, substations, project locations
- **GridStatus.io**: Real-time grid maps with LMP pricing overlays
- **Aurora**: Regional capacity maps with buildout projections

### Implementation Plan

#### 1.1 Base Map Infrastructure

**Technology Options (evaluated):**

| Option | Pros | Cons | Recommendation |
|--------|------|------|----------------|
| **Mapbox GL JS** | Beautiful, performant, good React support | Requires API key, usage-based pricing | Best for production |
| **Leaflet + OpenStreetMap** | Free, open-source, lightweight | Less polished, manual styling | Best for local-first |
| **deck.gl** | Excellent for large datasets, WebGL | Steeper learning curve | Best for performance |
| **React Simple Maps** | Simple, SVG-based, no API key | Limited interactivity | Best for MVP |

**Recommended Approach**: Start with **React Simple Maps** for US state-level views (no API key needed), add **Leaflet** for detailed interconnection point mapping.

#### 1.2 Map Layers to Implement

```
Layer 1: State/Region Choropleth
├── Queue capacity by state (MW)
├── Project count density
├── Average queue wait time
└── Withdrawal rate heatmap

Layer 2: ISO/RTO Boundaries
├── CAISO, ERCOT, PJM, MISO, SPP, NYISO, ISO-NE
├── Clickable regions for drill-down
└── Summary statistics on hover

Layer 3: Interconnection Points (POIs)
├── Substations with queue projects
├── Point size = MW capacity
├── Color = project status (active/withdrawn/operational)
└── Click for project details

Layer 4: Transmission Lines (Future)
├── Major transmission corridors
├── Congestion indicators
└── Planned upgrades
```

#### 1.3 Data Sources for Map Features

| Data Type | Source | Cost | Format |
|-----------|--------|------|--------|
| ISO boundaries | EIA/HIFLD | Free | GeoJSON |
| Substations | HIFLD (Homeland Infrastructure) | Free | Shapefile/GeoJSON |
| Transmission lines | HIFLD | Free | Shapefile |
| State boundaries | Natural Earth | Free | GeoJSON |
| Queue locations | LBNL data (lat/lon from county) | Already have | CSV |

#### 1.4 Implementation Steps

**Phase 1: State-Level Choropleth (1 week)**
```
frontend/components/maps/
├── USMap.tsx           # Base US map with state fills
├── MapLegend.tsx       # Color scale legend
├── MapTooltip.tsx      # Hover information
└── MapControls.tsx     # Layer toggles, zoom

frontend/app/grid/
└── page.tsx            # Integrate map component
```

**Phase 2: ISO Regions + Project Points (1 week)**
```
backend/gridgate/api/
└── geo.py              # GeoJSON endpoints

public/geo/
├── us-states.json      # State boundaries
├── iso-regions.json    # ISO/RTO boundaries
└── substations.json    # Major POIs
```

**Phase 3: Interactive Features (1 week)**
- Click-to-filter: Click state → filter all data
- Project clustering at zoom levels
- Search/locate specific projects on map
- Export map view as PNG

#### 1.5 Backend Changes

```python
# backend/gridgate/api/geo.py

@router.get("/api/geo/states")
def state_summary(db: Session = Depends(get_db)) -> list[dict]:
    """Aggregate metrics by state for choropleth."""
    return db.execute(text("""
        SELECT
            p.state,
            COUNT(*) as project_count,
            SUM(p.capacity_mw) as total_mw,
            AVG(JULIANDAY('now') - JULIANDAY(p.queue_date)) as avg_days
        FROM projects p
        WHERE p.state IS NOT NULL
        GROUP BY p.state
    """)).mappings().all()

@router.get("/api/geo/projects")
def project_locations(
    db: Session = Depends(get_db),
    market: str | None = None,
    status: str | None = None
) -> list[dict]:
    """Return project locations for map plotting."""
    # Return lat/lon + summary for each project
```

---

## Priority 2: Excel Integration (High Impact)

### What Competitors Have
- **Wood Mackenzie**: Excel plugin for data download, model templates
- **Bloomberg**: Full Excel Add-in with live data refresh
- **S&P Global**: API + Excel connector
- **Enverus**: Excel templates with Power Query connections

### Integration Options Analysis

#### Option A: REST API + Power Query (Recommended for MVP)

**How it works:**
1. GridGate exposes REST API (already done)
2. Users connect via Excel's Power Query / "Get Data from Web"
3. Automatic refresh on schedule

**Pros:**
- No plugin development needed
- Works with any Excel version (2016+)
- Users control their data flow
- Local-first compatible

**Implementation:**
```python
# backend/gridgate/api/export.py

@router.get("/api/export/projects.csv")
def export_projects_csv(db: Session = Depends(get_db)):
    """CSV export for Excel import."""
    projects = db.query(Project).all()
    # Return CSV with proper headers

@router.get("/api/export/portfolio-analysis.xlsx")
def export_portfolio_xlsx(
    project_ids: str,  # comma-separated
    db: Session = Depends(get_db)
):
    """Generate Excel workbook with analysis."""
    # Use openpyxl to create formatted workbook
```

**User workflow:**
1. Excel → Data → Get Data → From Web
2. Enter: `http://localhost:8000/api/export/projects.csv`
3. Configure refresh schedule
4. Data auto-updates

#### Option B: Excel Add-in (Office.js)

**How it works:**
- JavaScript-based add-in running in Excel task pane
- Communicates with local GridGate server
- Full interactivity within Excel

**Pros:**
- Rich UI within Excel
- Real-time sync
- Custom functions possible

**Cons:**
- Requires Microsoft 365 or Office 2016+
- More complex deployment
- Needs manifest hosting

**Implementation effort:** 2-3 weeks

```
gridgate-excel-addin/
├── manifest.xml          # Add-in definition
├── src/
│   ├── taskpane.html    # UI panel
│   ├── taskpane.ts      # Logic
│   └── functions.ts     # Custom Excel functions
└── package.json
```

**Custom Excel Functions Example:**
```typescript
// =GRIDGATE.PROJECT_IRR("proj-123")
// =GRIDGATE.QUEUE_POSITION("CAISO", "2024-01")
// =GRIDGATE.SURVIVAL_PROB("ERCOT", 365)
```

#### Option C: Python + xlwings (Power Users)

**How it works:**
- Python script controls Excel via xlwings
- Direct database access
- Full programmatic control

**Pros:**
- Maximum flexibility
- Works offline
- Integrates with existing Python workflows

**Cons:**
- Requires Python installation
- Not for casual Excel users

**Implementation:**
```python
# gridgate/excel/xlwings_integration.py
import xlwings as xw

def sync_projects_to_excel():
    """Push project data to active Excel workbook."""
    wb = xw.Book.caller()
    sheet = wb.sheets["Projects"]

    projects = get_all_projects()
    sheet.range("A2").value = [[p.name, p.capacity_mw, p.irr] for p in projects]
```

### Recommended Excel Strategy

| Phase | Approach | Effort | User Skill Required |
|-------|----------|--------|---------------------|
| **Phase 1** | CSV/JSON API + Power Query docs | 2 days | Basic Excel |
| **Phase 2** | Excel template workbook with pre-built queries | 1 week | Basic Excel |
| **Phase 3** | Office.js Add-in (optional) | 2-3 weeks | None |
| **Phase 4** | xlwings integration (optional) | 1 week | Python basics |

---

## Priority 3: Real-Time Grid Data (Medium Impact)

### What Competitors Have
- **GridStatus.io**: Live LMP, load, generation every 5 minutes
- **Enverus**: Real-time price feeds
- **Bloomberg**: Streaming market data

### Open Data Sources

| Data Type | Source | Update Frequency | API |
|-----------|--------|------------------|-----|
| **LMP Prices** | CAISO OASIS, ERCOT, PJM | 5-15 min | Yes (free) |
| **Grid Load** | EIA API | Hourly | Yes (free) |
| **Generation Mix** | EIA API | Hourly | Yes (free) |
| **Outages** | ISO websites | Daily | Varies |

### Implementation

```python
# backend/gridgate/services/grid_data.py

import httpx
from datetime import datetime, timedelta

CAISO_OASIS = "http://oasis.caiso.com/oasisapi/SingleZip"
EIA_API = "https://api.eia.gov/v2"

async def fetch_caiso_lmp(node: str, start: datetime, end: datetime) -> list[dict]:
    """Fetch LMP data from CAISO OASIS."""
    params = {
        "queryname": "PRC_LMP",
        "market_run_id": "RTM",
        "node": node,
        "startdatetime": start.strftime("%Y%m%dT%H:%M-0000"),
        "enddatetime": end.strftime("%Y%m%dT%H:%M-0000"),
    }
    async with httpx.AsyncClient() as client:
        resp = await client.get(CAISO_OASIS, params=params)
        # Parse XML response
        return parse_caiso_lmp(resp.content)

async def fetch_eia_grid_mix(region: str) -> dict:
    """Fetch current generation mix from EIA."""
    # EIA API v2 for electricity data
```

### New Endpoints

```python
# backend/gridgate/api/realtime.py

@router.get("/api/realtime/lmp/{iso}")
async def current_lmp(iso: str) -> dict:
    """Current LMP prices for ISO."""

@router.get("/api/realtime/load/{iso}")
async def current_load(iso: str) -> dict:
    """Current grid load."""

@router.get("/api/realtime/generation/{iso}")
async def generation_mix(iso: str) -> dict:
    """Current generation by fuel type."""
```

---

## Priority 4: Advanced Analytics (Medium Impact)

### What Competitors Have
- **Wood Mackenzie**: AI-based price forecasts, demand projections
- **Aurora**: Scenario modeling, long-term market forecasts
- **Bloomberg NEF**: Transition scenarios, technology cost curves

### Implementation Plan

#### 4.1 Price Forecasting (ML-based)

```python
# backend/gridgate/services/forecasting.py

from sklearn.ensemble import GradientBoostingRegressor
import numpy as np

def train_price_model(historical_prices: list[dict]) -> GradientBoostingRegressor:
    """Train price forecasting model on historical LMP data."""
    # Features: hour, day_of_week, month, load, temperature
    # Target: LMP price

def forecast_prices(model, horizon_hours: int = 168) -> list[dict]:
    """Generate price forecast for next N hours."""
```

#### 4.2 Scenario Analysis Tool

```python
# backend/gridgate/services/scenarios.py

@dataclass
class Scenario:
    name: str
    capex_multiplier: float = 1.0
    revenue_multiplier: float = 1.0
    interest_rate_delta: float = 0.0
    construction_delay_months: int = 0
    withdrawal_rate_multiplier: float = 1.0

def run_scenario(
    projects: list[Project],
    scenario: Scenario,
    db: Session
) -> dict:
    """Run portfolio through scenario assumptions."""
```

### New Frontend: Scenario Comparison

```
frontend/app/scenarios/
└── page.tsx

Components:
- ScenarioBuilder: Define custom scenarios
- ScenarioTable: Side-by-side comparison
- SensitivityChart: Tornado diagram of key variables
- StressTest: Extreme scenario impacts
```

---

## Priority 5: API & SDK (Medium Impact)

### What Competitors Have
- **Wood Mackenzie**: REST API, Python SDK
- **Bloomberg**: Comprehensive API suite
- **LevelTen**: API for PPA data

### Implementation

#### 5.1 Public API Documentation

```yaml
# Generate OpenAPI spec automatically from FastAPI
# Already available at /docs (Swagger UI) and /openapi.json
```

Add standalone documentation site:
```
docs/
├── api/
│   ├── getting-started.md
│   ├── authentication.md
│   ├── endpoints/
│   │   ├── projects.md
│   │   ├── risk.md
│   │   └── allocation.md
│   └── examples/
│       ├── python.md
│       └── curl.md
```

#### 5.2 Python SDK

```python
# gridgate-python/gridgate/client.py

class GridGateClient:
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self._session = httpx.Client()

    def projects(self) -> list[Project]:
        """List all projects."""
        resp = self._session.get(f"{self.base_url}/api/projects")
        return [Project(**p) for p in resp.json()]

    def survival_curve(self, market: str | None = None) -> SurvivalResult:
        """Get Kaplan-Meier survival curve."""
        params = {"market": market} if market else {}
        resp = self._session.get(f"{self.base_url}/api/risk/survival-curve", params=params)
        return SurvivalResult(**resp.json())

    def optimize_portfolio(
        self,
        project_ids: list[int],
        constraints: AllocationConstraints
    ) -> AllocationResult:
        """Run portfolio optimization."""
```

Publish to PyPI:
```bash
pip install gridgate
```

---

## Priority 6: PPA & Revenue Tracking (Lower Priority)

### What Competitors Have
- **LevelTen**: PPA marketplace, pricing indices
- **Wood Mackenzie**: PPA database, pricing benchmarks
- **Bloomberg**: PPA tracking

### Implementation

```python
# backend/gridgate/db.py

class PPA(Base):
    """Power Purchase Agreement tracking."""
    __tablename__ = "ppas"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    counterparty: Mapped[str] = mapped_column(String(200))
    contract_mw: Mapped[float] = mapped_column(Float)
    price_per_mwh: Mapped[float] = mapped_column(Float)
    escalation_pct: Mapped[float] = mapped_column(Float, default=0.0)
    term_years: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date] = mapped_column(Date)
    structure: Mapped[str] = mapped_column(String(50))  # fixed, indexed, collar
```

---

## Implementation Timeline

### Phase 1: Quick Wins ✅ COMPLETE
- [x] State-level choropleth map
- [x] CSV/Excel export endpoints
- [x] Power Query documentation (on Data page)
- [x] Region drill-down with project details
- [x] Flexible geo grouping (state/market)
- [ ] API documentation site (Swagger at /docs)

### Phase 2: Core Features (Weeks 3-4)
- [x] Interactive project map with zoom/pan
- [ ] ISO boundary layers
- [ ] Excel template workbook
- [ ] Real-time LMP integration (CAISO)
- [ ] Project point markers on map

### Phase 3: Advanced (Weeks 5-8)
- [ ] Scenario analysis tool
- [ ] Python SDK + PyPI publish
- [ ] Multi-ISO real-time data
- [ ] Price forecasting model

### Phase 4: Enterprise (Weeks 9-12)
- [ ] Excel Add-in (Office.js)
- [ ] Transmission line overlays
- [ ] PPA tracking module
- [ ] Congestion heatmaps

---

## Technical Dependencies

### New npm packages (frontend)
```json
{
  "react-simple-maps": "^3.0.0",
  "d3-geo": "^3.1.0",
  "topojson-client": "^3.1.0"
}
```

### New Python packages (backend)
```toml
[project.optional-dependencies]
excel = ["openpyxl>=3.1", "xlwings>=0.30"]
realtime = ["httpx>=0.27"]
ml = ["scikit-learn>=1.4"]
```

### GeoJSON Data Files
```
public/geo/
├── us-states-10m.json      # 500KB - TopoJSON US states
├── iso-regions.json        # 50KB - ISO/RTO boundaries
└── substations-major.json  # 200KB - Top 1000 substations
```

---

## Competitive Positioning Summary

| Feature | Wood Mac | Aurora | Enverus | GridGate (Current) | GridGate (Planned) |
|---------|----------|--------|---------|-------------------|-------------------|
| Queue Analytics | ✓ | ✓ | ✓ | ✓ | ✓ |
| Survival Analysis | ✗ | ✗ | ✗ | ✓ | ✓ |
| Portfolio Optimization | ✓ | ✓ | ✗ | ✓ | ✓ |
| Monte Carlo | ✓ | ✓ | ✗ | ✓ | ✓ |
| Interactive Maps | ✓ | ✓ | ✓ | ✗ | ✓ Phase 1-2 |
| Real-time Data | ✓ | ✗ | ✓ | ✗ | ✓ Phase 2 |
| Excel Integration | ✓ | ✓ | ✓ | ✗ | ✓ Phase 1 |
| API/SDK | ✓ | ✓ | ✓ | Partial | ✓ Phase 3 |
| AI Forecasting | ✓ | ✓ | ✓ | ✗ | ✓ Phase 3 |
| Local-first | ✗ | ✗ | ✗ | ✓ | ✓ |
| Open Source | ✗ | ✗ | ✗ | ✓ | ✓ |
| No Telemetry | ✗ | ✗ | ✗ | ✓ | ✓ |

**GridGate's Unique Value Proposition:**
1. **Local-first**: Data stays on user's machine
2. **Open source**: Full transparency, no vendor lock-in
3. **Survival analysis**: Only platform with Kaplan-Meier for queue risk
4. **Integrated finance**: DCF + risk + allocation in one tool
5. **Free**: No subscription fees

---

## Next Steps

1. **Immediate**: Start with map visualization (user requested)
2. **This week**: Add Excel CSV export with Power Query docs
3. **Next week**: ISO boundary map layer
4. **Following weeks**: Real-time data integration

Ready to begin implementation?

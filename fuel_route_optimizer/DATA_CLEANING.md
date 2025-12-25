# Data Cleaning: Fuel Price CSV Processing

## Overview

The raw CSV file (`fuel-prices-for-be-assessment.csv`) contains fuel price data that requires cleaning before use in the route optimizer. This document explains the data quality issues discovered and the cleaning rules implemented.

## Raw Data Issues

### 1. Non-USA Locations (620 rows dropped)

The CSV contains truck stops from Canada mixed with USA data. Canadian entries use provincial codes that could be confused with US states:

| Code | Country | Meaning |
|------|---------|---------|
| AB | Canada | Alberta |
| BC | Canada | British Columbia |
| ON | Canada | Ontario |
| MB | Canada | Manitoba |
| SK | Canada | Saskatchewan |
| NS | Canada | Nova Scotia |
| NB | Canada | New Brunswick |
| QC | Canada | Quebec |

**Problem:** The route optimizer uses OpenRouteService which routes across North America. Including Canadian stops would:
- Suggest fuel stops outside the USA for domestic routes
- Create confusion for USA-only applications
- Violate the implicit assumption that this is a USA fuel network

**Solution:** Filter by valid US state codes only (50 states + DC + territories).

### 2. Duplicate OPIS IDs (905 rows merged)

The same truck stop appears multiple times with different fuel prices. This occurs because a single location may sell multiple fuel types (diesel, biodiesel, etc.).

**Example from raw CSV:**
```
OPIS ID 20, "Sapp Bros Travel Center", North Platte, NE, $3.45
OPIS ID 20, "Sapp Bros. Petroleum", North Platte, NE, $3.52
```

**Problem:** Loading duplicates would:
- Cause database integrity issues (violated unique constraint)
- Over-represent certain stops in the optimization algorithm
- Create redundant entries that slow queries

**Solution:** Keep only one record per OPIS ID, using the minimum retail price for cost optimization benefit.

## Cleaning Rules Implemented

### Rule 1: USA-Only Filter
```python
US_STATE_CODES = {
    'AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'FL', 'GA',
    'HI', 'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD',
    'MA', 'MI', 'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ',
    'NM', 'NY', 'NC', 'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC',
    'SD', 'TN', 'TX', 'UT', 'VT', 'VA', 'WA', 'WV', 'WI', 'WY',
    'DC', 'PR', 'VI', 'GU', 'AS', 'MP'  # DC + territories
}

# Only keep rows where State is in this set
if state not in US_STATE_CODES:
    continue  # Skip non-USA
```

### Rule 2: Deduplication by OPIS ID
```python
# Keep minimum price for each unique OPIS ID
if opis_id in unique_stops:
    if retail_price < unique_stops[opis_id]['retail_price']:
        unique_stops[opis_id]['retail_price'] = retail_price
else:
    unique_stops[opis_id] = {...}  # New entry
```

### Rule 3: Idempotent Loading
The loader truncates and reloads the entire dataset each time, ensuring:
- No accumulation of stale data
- Consistent state regardless of previous runs
- Safe to run multiple times

## Data Cleaning Results

| Metric | Count |
|--------|-------|
| Total rows in CSV | 8,151 |
| Non-USA rows dropped | 620 (7.6%) |
| Parse errors | 0 |
| USA rows kept | 7,531 |
| Duplicates merged | 905 (12.0%) |
| **Unique USA stops** | **6,626** |

**Reduction:** 18.7% fewer records (8,151 → 6,626)

## Performance Benefits

1. **Smaller Database:** 6,626 records vs 8,151 (19% reduction)
2. **Faster Queries:** Unique constraint on `opis_id` creates automatic index
3. **Better Route Optimization:** No duplicate stops means cleaner R-tree spatial queries
4. **Lower Memory Usage:** Route calculations process fewer candidate stops

## State Distribution (Top 10)

| State | Stops | % of Total |
|-------|-------|------------|
| TX | 776 | 11.7% |
| IL | 329 | 5.0% |
| WI | 295 | 4.5% |
| GA | 284 | 4.3% |
| OH | 262 | 4.0% |
| MO | 249 | 3.8% |
| IA | 220 | 3.3% |
| PA | 217 | 3.3% |
| IN | 212 | 3.2% |
| VA | 198 | 3.0% |

Texas has the most truck stops, which makes sense given its size and major interstate highways (I-10, I-20, I-35, I-40).

## Running the Data Loader

```bash
# Standard load (cleans and imports)
python manage.py load_fuel_data

# Dry run (show cleaning stats without loading)
python manage.py load_fuel_data --dry-run

# Custom CSV file
python manage.py load_fuel_data --csv-file /path/to/custom.csv
```

## Database Schema

```sql
CREATE TABLE route_optimizer_truckstop (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opis_id INTEGER UNIQUE NOT NULL,  -- Unique constraint added
    name VARCHAR(200) NOT NULL,
    address VARCHAR(300) NOT NULL,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(10) NOT NULL,
    rack_id INTEGER NOT NULL,
    retail_price DECIMAL(5,2) NOT NULL,
    latitude DOUBLE NULL,
    longitude DOUBLE NULL
);

CREATE INDEX idx_opis_id ON route_optimizer_truckstop(opis_id);
CREATE INDEX idx_state ON route_optimizer_truckstop(state);
CREATE INDEX idx_retail_price ON route_optimizer_truckstop(retail_price);
```

## Verification

After loading, verify the data:

```python
from route_optimizer.models import TruckStop

# Count
TruckStop.objects.count()  # Should be 6,626

# No duplicates
from django.db.models import Count
dupes = TruckStop.objects.values('opis_id').annotate(
    count=Count('id')
).filter(count__gt=1)
assert dupes.count() == 0  # No duplicates

# No Canadian entries
canadian = TruckStop.objects.filter(
    state__in=['AB', 'BC', 'ON', 'MB', 'SK', 'NS', 'NB', 'QC']
)
assert canadian.count() == 0  # No Canadian stops
```

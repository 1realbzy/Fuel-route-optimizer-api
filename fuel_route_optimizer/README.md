# 🚛 Django Fuel Route Optimizer API

A Django REST API that calculates the most cost-effective fuel route between two US locations, considering fuel prices from 8,151 truck stops and a vehicle with 500-mile range.

## 📋 Table of Contents

- [Features](#-features)
- [Requirements](#-requirements)
- [Quick Start](#-quick-start)
- [API Documentation](#-api-documentation)
- [Configuration](#-configuration)
- [Data Loading](#-data-loading)
- [Algorithm Overview](#-algorithm-overview)
- [Testing](#-testing)
- [Project Structure](#-project-structure)

## ✨ Features

- **Route Optimization**: Calculates optimal fuel stops to minimize total fuel cost
- **Real Fuel Prices**: Uses actual prices from 8,151 truck stops in the CSV database
- **500-Mile Constraint**: Respects the vehicle's 500-mile maximum range between stops
- **10 MPG Efficiency**: Uses exact 10 miles per gallon fuel efficiency
- **Map Visualization**: Returns route polylines and waypoints for map display
- **Fast Response**: Optimized for < 5 second response time
- **Minimal API Calls**: Uses only 1-3 routing API calls per request

## 📦 Requirements

- Python 3.10+
- Django 5.0+
- OpenRouteService API key (free tier)

## 🚀 Quick Start

### 1. Clone and Setup Environment

```bash
# Navigate to the project directory
cd fuel_route_optimizer

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables

```bash
# Copy the example environment file
copy .env.example .env  # Windows
# OR
cp .env.example .env  # macOS/Linux

# Edit .env and add your OpenRouteService API key
# Get a free key at: https://openrouteservice.org/
```

Edit `.env`:
```env
OPENROUTESERVICE_API_KEY=your_api_key_here
DJANGO_SECRET_KEY=your-secure-secret-key
DEBUG=True
```

### 3. Initialize Database

```bash
# Run migrations
python manage.py makemigrations
python manage.py migrate

# Load fuel price data from CSV (8,151 truck stops)
python manage.py load_fuel_data
```

### 4. Geocode Truck Stops

This step is **required** to enable fuel stop optimization. Choose one option:

**Option A - Geocode specific states (Recommended for testing):**
```bash
# Geocode only California stops (for SF to LA test route)
python manage.py geocode_stops --states CA --limit 500

# For cross-country testing, geocode key states:
python manage.py geocode_stops --states CA,NV,AZ,NM,TX,OK,AR,TN,VA,MD --limit 1000
```

**Option B - Geocode all stops (Takes several hours due to rate limiting):**
```bash
python manage.py geocode_stops --delay 1.0
```

### 5. Run the Server

```bash
python manage.py runserver
```

The API is now available at `http://localhost:8000/api/`

## 📚 API Documentation

### Base URL
```
http://localhost:8000/api/
```

### Endpoints

#### POST /route/optimize/

Calculate optimal fuel route between two locations.

**Request:**
```json
{
  "start_location": "San Francisco, CA",
  "end_location": "Los Angeles, CA"
}
```

**Response: 200 OK**
```json
{
  "route": {
    "start_location": "San Francisco, CA",
    "end_location": "Los Angeles, CA",
    "total_distance_miles": 380.5,
    "total_fuel_cost_usd": 187.25,
    "fuel_efficiency_mpg": 10,
    "total_fuel_gallons": 38.05
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "truck_stop_name": "Flying J #123",
      "address": "123 Highway 99, Bakersfield, CA",
      "city": "Bakersfield",
      "state": "CA",
      "fuel_price_per_gallon": 4.95,
      "gallons_purchased": 50.0,
      "cost_at_stop": 247.50,
      "distance_from_start": 112.3,
      "distance_to_next": 268.2
    }
  ],
  "map_data": {
    "route_polyline": "encoded_polyline_string",
    "waypoints": [
      {"lat": 37.7749, "lng": -122.4194, "type": "start", "label": "San Francisco, CA"},
      {"lat": 35.3733, "lng": -119.0187, "type": "fuel_stop", "label": "Fuel Stop 1"},
      {"lat": 34.0522, "lng": -118.2437, "type": "destination", "label": "Los Angeles, CA"}
    ]
  },
  "api_metadata": {
    "routing_api_used": "OpenRouteService",
    "routing_api_calls_made": 1,
    "response_time_seconds": 2.4
  }
}
```

**Error Responses:**

- **400 Bad Request** - Invalid input
```json
{
  "error": "validation_error",
  "message": "Invalid input data",
  "details": {"start_location": ["This field is required."]}
}
```

- **400 Bad Request** - Invalid location
```json
{
  "error": "invalid_location",
  "message": "Could not find location: Invalid City, XX"
}
```

- **500 Internal Server Error** - Server error
```json
{
  "error": "server_error",
  "message": "An unexpected error occurred"
}
```

#### GET /health/

Health check endpoint.

**Response: 200 OK**
```json
{
  "status": "healthy",
  "truck_stops_loaded": 8151,
  "truck_stops_geocoded": 500,
  "vehicle_specs": {
    "max_range_miles": 500,
    "fuel_efficiency_mpg": 10,
    "tank_capacity_gallons": 50
  }
}
```

### Example API Calls

**Using cURL:**
```bash
curl -X POST http://localhost:8000/api/route/optimize/ \
  -H "Content-Type: application/json" \
  -d '{"start_location": "San Francisco, CA", "end_location": "Los Angeles, CA"}'
```

**Using Python requests:**
```python
import requests

response = requests.post(
    'http://localhost:8000/api/route/optimize/',
    json={
        'start_location': 'San Francisco, CA',
        'end_location': 'Los Angeles, CA'
    }
)
print(response.json())
```

**Using Postman:**
1. Create a new POST request to `http://localhost:8000/api/route/optimize/`
2. Set Body to "raw" and "JSON"
3. Enter: `{"start_location": "San Francisco, CA", "end_location": "Los Angeles, CA"}`
4. Click Send

## ⚙️ Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENROUTESERVICE_API_KEY` | API key for OpenRouteService | (required) |
| `DJANGO_SECRET_KEY` | Django secret key | Auto-generated |
| `DEBUG` | Enable debug mode | `True` |
| `GEOCODING_SERVICE` | Geocoding service (nominatim/openrouteservice) | `nominatim` |

### Vehicle Specifications (Configured in settings.py)

| Setting | Value | Description |
|---------|-------|-------------|
| `VEHICLE_MAX_RANGE_MILES` | 500 | Maximum distance on full tank |
| `VEHICLE_FUEL_EFFICIENCY_MPG` | 10 | Fuel efficiency (miles per gallon) |
| `VEHICLE_TANK_CAPACITY_GALLONS` | 50 | Tank capacity (500/10 = 50) |

## 📊 Data Loading

### CSV File Structure

The fuel price data comes from `fuel-prices-for-be-assessment.csv`:

| Column | Description |
|--------|-------------|
| `OPIS Truckstop ID` | Unique truck stop identifier |
| `Truckstop Name` | Name of the truck stop |
| `Address` | Street address |
| `City` | City name |
| `State` | 2-letter state code |
| `Rack ID` | Rack identifier |
| `Retail Price` | Price per gallon in USD |

### Management Commands

**Load fuel data:**
```bash
python manage.py load_fuel_data
python manage.py load_fuel_data --clear  # Clear existing data first
python manage.py load_fuel_data --csv-file /path/to/custom.csv
```

**Geocode truck stops:**
```bash
python manage.py geocode_stops  # Geocode all
python manage.py geocode_stops --limit 100  # Limit count
python manage.py geocode_stops --states CA,NV,AZ  # Specific states
python manage.py geocode_stops --delay 2.0  # Increase delay (rate limiting)
python manage.py geocode_stops --force  # Re-geocode existing
```

## 🧠 Algorithm Overview

The fuel optimization uses a **greedy algorithm** with look-ahead:

### Strategy

1. **Start with full tank** (50 gallons = 500 miles range)
2. **Find nearby truck stops** along the route (within 25 miles of route)
3. **Decision window**: Wait until 60% of range consumed before considering stops
4. **Select cheapest stop** within reachable range in the decision window
5. **Fill to full tank** at each stop
6. **Repeat** until destination is reachable

### Constraints

- **NEVER exceed 500 miles** between fuel stops
- **Always use 10 MPG** for fuel calculations
- **Use actual CSV prices** for cost calculation
- **Minimize total fuel cost** (not just distance)

### Performance Optimizations

- **Spatial indexing**: Bounding box queries for fast stop lookup
- **Route sampling**: Check every 25 miles, not every coordinate
- **Database indexes**: Optimized queries on lat/lng and price
- **Single API call**: Get complete route in one request

## 🧪 Testing

### Run All Tests
```bash
python manage.py test route_optimizer
```

### Run Specific Test Class
```bash
python manage.py test route_optimizer.tests.FuelOptimizerTest
```

### Test Routes

**Test 1: Short Route (No fuel stops needed)**
```json
{
  "start_location": "San Francisco, CA",
  "end_location": "Los Angeles, CA"
}
```
Expected: ~380 miles, 0 fuel stops (can complete on initial full tank)

**Test 2: Medium Route (1-2 fuel stops)**
```json
{
  "start_location": "Los Angeles, CA",
  "end_location": "Phoenix, AZ"
}
```
Expected: ~370 miles, 0-1 fuel stops

**Test 3: Long Route (Multiple stops)**
```json
{
  "start_location": "San Francisco, CA",
  "end_location": "Las Vegas, NV"
}
```
Expected: ~570 miles, 1-2 fuel stops

## 📁 Project Structure

```
fuel_route_optimizer/
├── manage.py                          # Django management script
├── requirements.txt                   # Python dependencies
├── README.md                          # This file
├── .env.example                       # Environment variables template
├── db.sqlite3                         # SQLite database (created on setup)
├── config/
│   ├── __init__.py
│   ├── settings.py                    # Django settings
│   ├── urls.py                        # Root URL configuration
│   └── wsgi.py                        # WSGI entry point
└── route_optimizer/
    ├── __init__.py
    ├── apps.py                        # App configuration
    ├── models.py                      # TruckStop model
    ├── serializers.py                 # DRF serializers
    ├── views.py                       # API views
    ├── urls.py                        # App URL configuration
    ├── tests.py                       # Unit and integration tests
    ├── admin.py                       # Django admin (optional)
    ├── services/
    │   ├── __init__.py
    │   ├── route_service.py           # OpenRouteService integration
    │   ├── fuel_optimizer.py          # Fuel stop optimization algorithm
    │   └── map_service.py             # Map data generation
    ├── utils/
    │   ├── __init__.py
    │   └── geo_utils.py               # Geographic utilities
    └── management/
        └── commands/
            ├── __init__.py
            ├── load_fuel_data.py      # CSV import command
            └── geocode_stops.py       # Geocoding command
```

## 🔑 API Keys

### OpenRouteService (Required)

1. Visit https://openrouteservice.org/
2. Sign up for a free account
3. Navigate to your dashboard
4. Copy your API key
5. Add to `.env`: `OPENROUTESERVICE_API_KEY=your_key_here`

**Free Tier Limits:**
- 2,000 requests per day
- Sufficient for development and testing

## 📝 Notes

### Geocoding Strategy

Due to the large number of truck stops (8,151), full geocoding is time-consuming. Recommended strategies:

1. **Demo/Testing**: Geocode only states along your test routes (~500 stops)
2. **Regional**: Geocode major highway corridor states (~2,000 stops)
3. **Full**: Geocode all stops (takes ~3 hours with rate limiting)

### Performance Considerations

- API response time target: < 5 seconds
- Routing API calls: 1 (sometimes 2-3 for complex routes)
- Database is SQLite for simplicity; consider PostgreSQL for production

### Limitations

- Requires geocoded truck stops (run `geocode_stops` command)
- Locations must be within USA (continental US + Alaska + Hawaii)
- Maximum route distance: 10,000 miles
- Assumes always starting with full tank

## 🆘 Troubleshooting

### "No geocoded truck stops found"
Run the geocoding command:
```bash
python manage.py geocode_stops --states CA --limit 500
```

### "Routing API call failed"
Check your OpenRouteService API key is set correctly in `.env`

### "Could not geocode location"
Ensure location is in valid format: "City, State" or "Full Address, City, State"

### Response time > 5 seconds
- Reduce route distance
- Ensure database indexes exist
- Check network latency to OpenRouteService

## 📄 License

This project is created for assessment purposes.

## 👤 Author

Created for the Django Fuel Route Optimizer API Assessment.

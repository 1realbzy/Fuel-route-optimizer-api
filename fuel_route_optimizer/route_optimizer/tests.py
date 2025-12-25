"""
Tests for the Route Optimizer API.
"""
import json
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status
from unittest.mock import patch, MagicMock

from .models import TruckStop
from .services.fuel_optimizer import FuelOptimizer, FuelStop
from .services.route_service import RouteService, RouteResult
from .utils.geo_utils import haversine_distance, decode_polyline


class TruckStopModelTest(TestCase):
    """Tests for the TruckStop model."""
    
    def setUp(self):
        """Create test truck stop."""
        self.truck_stop = TruckStop.objects.create(
            opis_id=12345,
            name="Test Flying J",
            address="123 Highway 99",
            city="Bakersfield",
            state="CA",
            rack_id=100,
            retail_price=3.999,
            latitude=35.3733,
            longitude=-119.0187
        )
    
    def test_truck_stop_creation(self):
        """Test truck stop is created correctly."""
        self.assertEqual(self.truck_stop.name, "Test Flying J")
        self.assertEqual(self.truck_stop.retail_price, 3.999)
        self.assertEqual(self.truck_stop.state, "CA")
    
    def test_truck_stop_str(self):
        """Test string representation."""
        expected = "Test Flying J - Bakersfield, CA ($4.00/gal)"
        self.assertEqual(str(self.truck_stop), expected)
    
    def test_has_coordinates(self):
        """Test has_coordinates property."""
        self.assertTrue(self.truck_stop.has_coordinates)
        
        # Test without coordinates
        stop_no_coords = TruckStop.objects.create(
            opis_id=99999,
            name="No Coords Stop",
            address="456 Main St",
            city="Phoenix",
            state="AZ",
            rack_id=200,
            retail_price=3.50
        )
        self.assertFalse(stop_no_coords.has_coordinates)
    
    def test_full_address(self):
        """Test full_address property."""
        expected = "123 Highway 99, Bakersfield, CA, USA"
        self.assertEqual(self.truck_stop.full_address, expected)


class GeoUtilsTest(TestCase):
    """Tests for geographic utility functions."""
    
    def test_haversine_distance_same_point(self):
        """Test distance between same point is 0."""
        distance = haversine_distance(37.7749, -122.4194, 37.7749, -122.4194)
        self.assertEqual(distance, 0.0)
    
    def test_haversine_distance_sf_to_la(self):
        """Test distance between SF and LA."""
        # San Francisco: 37.7749, -122.4194
        # Los Angeles: 34.0522, -118.2437
        distance = haversine_distance(37.7749, -122.4194, 34.0522, -118.2437)
        # Should be approximately 347 miles (straight line)
        self.assertAlmostEqual(distance, 347, delta=10)
    
    def test_haversine_distance_ny_to_chicago(self):
        """Test distance between NYC and Chicago."""
        # NYC: 40.7128, -74.0060
        # Chicago: 41.8781, -87.6298
        distance = haversine_distance(40.7128, -74.0060, 41.8781, -87.6298)
        # Should be approximately 713 miles
        self.assertAlmostEqual(distance, 713, delta=20)


class FuelOptimizerTest(TestCase):
    """Tests for the fuel optimization algorithm."""
    
    def setUp(self):
        """Create test data."""
        self.optimizer = FuelOptimizer()
        
        # Create test truck stops along a route
        self.stops = []
        for i, data in enumerate([
            {"city": "Fresno", "lat": 36.7378, "lng": -119.7871, "price": 3.50},
            {"city": "Bakersfield", "lat": 35.3733, "lng": -119.0187, "price": 3.75},
            {"city": "Barstow", "lat": 34.8958, "lng": -117.0173, "price": 3.25},
        ]):
            stop = TruckStop.objects.create(
                opis_id=1000 + i,
                name=f"Test Stop {data['city']}",
                address=f"Highway 99, {data['city']}",
                city=data['city'],
                state="CA",
                rack_id=100,
                retail_price=data['price'],
                latitude=data['lat'],
                longitude=data['lng']
            )
            self.stops.append(stop)
    
    def test_optimizer_initialization(self):
        """Test optimizer has correct settings."""
        self.assertEqual(self.optimizer.max_range, 500)
        self.assertEqual(self.optimizer.mpg, 10)
        self.assertEqual(self.optimizer.tank_capacity, 50)
    
    def test_short_route_no_stops_needed(self):
        """Test that short routes don't need fuel stops."""
        # Route of 300 miles - well within 500 mile range
        coordinates = [
            (37.7749, -122.4194),  # SF
            (34.0522, -118.2437)   # LA
        ]
        
        result = self.optimizer.optimize_fuel_stops(
            route_coordinates=coordinates,
            total_distance=300,
            start_coords=coordinates[0],
            end_coords=coordinates[1]
        )
        
        self.assertTrue(result.success)
        self.assertEqual(len(result.fuel_stops), 0)
        self.assertEqual(result.total_fuel_cost, 0)
    
    def test_validation_passes_for_valid_route(self):
        """Test validation for valid optimization."""
        fuel_stops = []  # Short route, no stops needed
        is_valid, errors = self.optimizer.validate_optimization(fuel_stops, 400)
        self.assertTrue(is_valid)
        self.assertEqual(len(errors), 0)
    
    def test_validation_fails_for_too_long_segment(self):
        """Test validation fails when segment exceeds 500 miles."""
        # Create a stop that's too far from start
        mock_stop = MagicMock()
        mock_stop.stop_number = 1
        mock_stop.distance_from_start = 600  # Too far!
        
        fuel_stops = [mock_stop]
        is_valid, errors = self.optimizer.validate_optimization(fuel_stops, 1000)
        self.assertFalse(is_valid)
        self.assertTrue(any('exceeds' in e for e in errors))


class RouteOptimizeAPITest(APITestCase):
    """Tests for the /api/route/optimize/ endpoint."""
    
    def setUp(self):
        """Set up test data."""
        # Create some test truck stops
        TruckStop.objects.create(
            opis_id=1,
            name="Test Stop 1",
            address="123 Test St",
            city="Bakersfield",
            state="CA",
            rack_id=100,
            retail_price=3.50,
            latitude=35.3733,
            longitude=-119.0187
        )
    
    def test_missing_start_location(self):
        """Test error when start_location is missing."""
        response = self.client.post(
            '/api/route/optimize/',
            {'end_location': 'Los Angeles, CA'},
            format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_missing_end_location(self):
        """Test error when end_location is missing."""
        response = self.client.post(
            '/api/route/optimize/',
            {'start_location': 'San Francisco, CA'},
            format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_same_start_and_end(self):
        """Test error when start equals end."""
        response = self.client.post(
            '/api/route/optimize/',
            {
                'start_location': 'San Francisco, CA',
                'end_location': 'San Francisco, CA'
            },
            format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_empty_start_location(self):
        """Test error when start_location is empty."""
        response = self.client.post(
            '/api/route/optimize/',
            {
                'start_location': '',
                'end_location': 'Los Angeles, CA'
            },
            format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class HealthCheckAPITest(APITestCase):
    """Tests for the /api/health/ endpoint."""
    
    def test_health_check(self):
        """Test health check returns OK."""
        response = self.client.get('/api/health/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'healthy')
    
    def test_health_check_shows_truck_stop_count(self):
        """Test health check shows truck stop count."""
        # Create test stops
        TruckStop.objects.create(
            opis_id=1, name="Test 1", address="Addr", city="City",
            state="CA", rack_id=1, retail_price=3.0
        )
        TruckStop.objects.create(
            opis_id=2, name="Test 2", address="Addr", city="City",
            state="CA", rack_id=1, retail_price=3.0, latitude=35.0, longitude=-119.0
        )
        
        response = self.client.get('/api/health/')
        self.assertEqual(response.data['truck_stops_loaded'], 2)
        self.assertEqual(response.data['truck_stops_geocoded'], 1)

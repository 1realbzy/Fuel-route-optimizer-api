"""
Route Service - Handles routing API integration with OpenRouteService.
Gets routes, polylines, and distance information.
"""
import requests
import logging
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass
from django.conf import settings
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError

from ..utils.geo_utils import decode_polyline, calculate_route_distance

logger = logging.getLogger(__name__)


@dataclass
class RouteResult:
    """Result from routing API."""
    success: bool
    distance_miles: float
    duration_seconds: float
    polyline: str
    coordinates: List[Tuple[float, float]]
    start_coords: Tuple[float, float]
    end_coords: Tuple[float, float]
    api_calls_made: int
    error_message: Optional[str] = None


class RouteService:
    """
    Service for calculating routes using OpenRouteService API.
    Provides route calculation with minimal API calls (target: 1 call per request).
    """
    
    METERS_TO_MILES = 0.000621371
    
    def __init__(self):
        self.api_key = settings.OPENROUTESERVICE_API_KEY
        self.base_url = settings.OPENROUTESERVICE_BASE_URL
        self.timeout = settings.ROUTING_API_TIMEOUT_SECONDS
        self.api_calls_made = 0
        
        # Initialize geocoder for location string to coordinates conversion
        self.geocoder = Nominatim(
            user_agent="fuel_route_optimizer_django_app",
            timeout=10
        )
    
    def get_route(
        self,
        start_location: str,
        end_location: str,
        waypoints: Optional[List[Tuple[float, float]]] = None
    ) -> RouteResult:
        """
        Get route between two locations.
        
        Args:
            start_location: Start location string (e.g., "San Francisco, CA")
            end_location: End location string (e.g., "Los Angeles, CA")
            waypoints: Optional intermediate waypoints as (lat, lng) tuples
        
        Returns:
            RouteResult with route details
        """
        self.api_calls_made = 0
        
        try:
            # Geocode start and end locations
            start_coords = self._geocode_location(start_location)
            if not start_coords:
                return RouteResult(
                    success=False,
                    distance_miles=0,
                    duration_seconds=0,
                    polyline="",
                    coordinates=[],
                    start_coords=(0, 0),
                    end_coords=(0, 0),
                    api_calls_made=self.api_calls_made,
                    error_message=f"Could not geocode start location: {start_location}"
                )
            
            end_coords = self._geocode_location(end_location)
            if not end_coords:
                return RouteResult(
                    success=False,
                    distance_miles=0,
                    duration_seconds=0,
                    polyline="",
                    coordinates=[],
                    start_coords=start_coords,
                    end_coords=(0, 0),
                    api_calls_made=self.api_calls_made,
                    error_message=f"Could not geocode end location: {end_location}"
                )
            
            # Build coordinates list for routing API
            coordinates = [
                [start_coords[1], start_coords[0]],  # ORS uses [lng, lat]
            ]
            
            if waypoints:
                for wp in waypoints:
                    coordinates.append([wp[1], wp[0]])
            
            coordinates.append([end_coords[1], end_coords[0]])
            
            # Call routing API
            route_data = self._call_routing_api(coordinates)
            
            if not route_data:
                return RouteResult(
                    success=False,
                    distance_miles=0,
                    duration_seconds=0,
                    polyline="",
                    coordinates=[],
                    start_coords=start_coords,
                    end_coords=end_coords,
                    api_calls_made=self.api_calls_made,
                    error_message="Routing API call failed"
                )
            
            # Extract route information
            route = route_data['routes'][0]
            summary = route['summary']
            
            distance_meters = summary['distance']
            distance_miles = distance_meters * self.METERS_TO_MILES
            duration_seconds = summary['duration']
            
            # Get polyline (encoded geometry)
            polyline = route['geometry']
            
            # Decode polyline to coordinates
            route_coordinates = decode_polyline(polyline)
            
            return RouteResult(
                success=True,
                distance_miles=distance_miles,
                duration_seconds=duration_seconds,
                polyline=polyline,
                coordinates=route_coordinates,
                start_coords=start_coords,
                end_coords=end_coords,
                api_calls_made=self.api_calls_made
            )
            
        except Exception as e:
            logger.exception(f"Error getting route: {e}")
            return RouteResult(
                success=False,
                distance_miles=0,
                duration_seconds=0,
                polyline="",
                coordinates=[],
                start_coords=(0, 0),
                end_coords=(0, 0),
                api_calls_made=self.api_calls_made,
                error_message=str(e)
            )
    
    def _geocode_location(self, location: str) -> Optional[Tuple[float, float]]:
        """
        Convert location string to coordinates using Nominatim.
        
        Args:
            location: Location string (e.g., "San Francisco, CA")
        
        Returns:
            (latitude, longitude) tuple or None
        """
        try:
            # Append USA to improve geocoding accuracy
            search_query = location
            if 'USA' not in location.upper() and 'UNITED STATES' not in location.upper():
                search_query = f"{location}, USA"
            
            result = self.geocoder.geocode(search_query)
            
            if result:
                return (result.latitude, result.longitude)
            
            # Try without USA suffix
            result = self.geocoder.geocode(location)
            if result:
                return (result.latitude, result.longitude)
            
            return None
            
        except (GeocoderTimedOut, GeocoderServiceError) as e:
            logger.warning(f"Geocoding failed for {location}: {e}")
            return None
    
    def _call_routing_api(
        self,
        coordinates: List[List[float]]
    ) -> Optional[Dict[str, Any]]:
        """
        Call OpenRouteService directions API.
        
        Args:
            coordinates: List of [lng, lat] coordinates
        
        Returns:
            API response data or None
        """
        if not self.api_key:
            logger.error("OpenRouteService API key not configured")
            return None
        
        url = f"{self.base_url}/v2/directions/driving-hgv"  # Heavy goods vehicle
        
        headers = {
            'Authorization': self.api_key,
            'Content-Type': 'application/json',
            'Accept': 'application/json, application/geo+json'
        }
        
        body = {
            'coordinates': coordinates,
            'instructions': False,
            'geometry': True,
            'units': 'm'
        }
        
        try:
            self.api_calls_made += 1
            
            response = requests.post(
                url,
                json=body,
                headers=headers,
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(
                    f"Routing API error: {response.status_code} - {response.text}"
                )
                return None
                
        except requests.RequestException as e:
            logger.exception(f"Routing API request failed: {e}")
            return None
    
    def get_route_with_stops(
        self,
        start_location: str,
        end_location: str,
        fuel_stops: List[Tuple[float, float]]
    ) -> RouteResult:
        """
        Get route with specific fuel stop waypoints.
        This makes a single API call with all waypoints.
        
        Args:
            start_location: Start location string
            end_location: End location string
            fuel_stops: List of (lat, lng) coordinates for fuel stops
        
        Returns:
            RouteResult with complete route through all stops
        """
        return self.get_route(
            start_location=start_location,
            end_location=end_location,
            waypoints=fuel_stops
        )
    
    def validate_location_in_usa(self, location: str) -> Tuple[bool, Optional[str]]:
        """
        Validate that a location is within the USA.
        
        Args:
            location: Location string to validate
        
        Returns:
            (is_valid, error_message) tuple
        """
        coords = self._geocode_location(location)
        
        if not coords:
            return False, f"Could not find location: {location}"
        
        lat, lng = coords
        
        # Approximate USA bounding box (continental US + Alaska + Hawaii)
        # Continental US: lat 24-49, lng -125 to -67
        # Alaska: lat 51-72, lng -180 to -130
        # Hawaii: lat 18-23, lng -161 to -154
        
        in_continental = (24 <= lat <= 49) and (-125 <= lng <= -67)
        in_alaska = (51 <= lat <= 72) and (-180 <= lng <= -130)
        in_hawaii = (18 <= lat <= 23) and (-161 <= lng <= -154)
        
        if in_continental or in_alaska or in_hawaii:
            return True, None
        
        return False, f"Location appears to be outside USA: {location}"

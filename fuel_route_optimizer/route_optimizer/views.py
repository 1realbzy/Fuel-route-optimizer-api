"""
Views for the Route Optimizer API.
Handles the POST /api/route/optimize/ endpoint.
"""
import time
import logging
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.conf import settings

from .serializers import (
    RouteOptimizeRequestSerializer,
    RouteOptimizeResponseSerializer,
)
from .services.route_service import RouteService
from .services.fuel_optimizer import FuelOptimizer
from .services.map_service import MapService

logger = logging.getLogger(__name__)


class RouteOptimizeView(APIView):
    """
    API endpoint for calculating optimal fuel routes.
    
    POST /api/route/optimize/
    
    Calculates the most cost-effective fuel route between two US locations,
    considering fuel prices from 8,151 truck stops and a vehicle with
    500-mile range and 10 MPG fuel efficiency.
    
    Request Body:
        {
            "start_location": "San Francisco, CA",
            "end_location": "Los Angeles, CA"
        }
    
    Response:
        {
            "route": {
                "start_location": "San Francisco, CA",
                "end_location": "Los Angeles, CA",
                "total_distance_miles": 380.5,
                "total_fuel_cost_usd": 187.25,
                "fuel_efficiency_mpg": 10,
                "total_fuel_gallons": 38.05
            },
            "fuel_stops": [...],
            "map_data": {...},
            "api_metadata": {...}
        }
    """
    
    def post(self, request):
        """Handle POST request for route optimization."""
        start_time = time.time()
        
        # Validate input
        serializer = RouteOptimizeRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {
                    'error': 'validation_error',
                    'message': 'Invalid input data',
                    'details': serializer.errors
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        
        start_location = serializer.validated_data['start_location']
        end_location = serializer.validated_data['end_location']
        
        logger.info(f"Route optimization request: {start_location} -> {end_location}")
        
        try:
            # Initialize services
            route_service = RouteService()
            fuel_optimizer = FuelOptimizer()
            map_service = MapService()
            
            # Validate locations are in USA
            is_valid, error = route_service.validate_location_in_usa(start_location)
            if not is_valid:
                return Response(
                    {
                        'error': 'invalid_location',
                        'message': error
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            is_valid, error = route_service.validate_location_in_usa(end_location)
            if not is_valid:
                return Response(
                    {
                        'error': 'invalid_location',
                        'message': error
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Get route from routing API (1 API call)
            route_result = route_service.get_route(start_location, end_location)
            
            if not route_result.success:
                return Response(
                    {
                        'error': 'routing_error',
                        'message': route_result.error_message or 'Could not calculate route'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Validate route distance (max 10,000 miles)
            if route_result.distance_miles > 10000:
                return Response(
                    {
                        'error': 'route_too_long',
                        'message': f'Route distance ({route_result.distance_miles:.0f} miles) '
                                   f'exceeds maximum allowed (10,000 miles)'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Optimize fuel stops
            optimization_result = fuel_optimizer.optimize_fuel_stops(
                route_coordinates=route_result.coordinates,
                total_distance=route_result.distance_miles,
                start_coords=route_result.start_coords,
                end_coords=route_result.end_coords
            )
            
            if not optimization_result.success:
                return Response(
                    {
                        'error': 'optimization_error',
                        'message': optimization_result.error_message or 'Could not optimize fuel stops'
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            # Validate the optimization (500-mile constraint)
            is_valid, errors = fuel_optimizer.validate_optimization(
                optimization_result.fuel_stops,
                route_result.distance_miles
            )
            
            if not is_valid:
                logger.warning(f"Optimization validation warnings: {errors}")
            
            # Generate map data
            fuel_stop_coords = [
                stop.coordinates for stop in optimization_result.fuel_stops
            ]
            
            map_data = map_service.generate_map_data(
                start_coords=route_result.start_coords,
                end_coords=route_result.end_coords,
                fuel_stop_coords=fuel_stop_coords,
                route_polyline=route_result.polyline,
                start_label=start_location,
                end_label=end_location
            )
            
            # Format fuel stops for response
            fuel_stops_data = []
            for stop in optimization_result.fuel_stops:
                fuel_stops_data.append({
                    'stop_number': stop.stop_number,
                    'truck_stop_name': stop.truck_stop.name,
                    'address': stop.truck_stop.address,
                    'city': stop.truck_stop.city,
                    'state': stop.truck_stop.state,
                    'fuel_price_per_gallon': round(stop.truck_stop.retail_price, 3),
                    'gallons_purchased': round(stop.gallons_purchased, 2),
                    'cost_at_stop': round(stop.cost_at_stop, 2),
                    'distance_from_start': round(stop.distance_from_start, 1),
                    'distance_to_next': round(stop.distance_to_next, 1)
                })
            
            # Calculate response time
            response_time = time.time() - start_time
            
            # Build response
            response_data = {
                'route': {
                    'start_location': start_location,
                    'end_location': end_location,
                    'total_distance_miles': round(route_result.distance_miles, 1),
                    'total_fuel_cost_usd': round(optimization_result.total_fuel_cost, 2),
                    'fuel_efficiency_mpg': settings.VEHICLE_FUEL_EFFICIENCY_MPG,  # Always 10
                    'total_fuel_gallons': round(optimization_result.total_gallons, 2)
                },
                'fuel_stops': fuel_stops_data,
                'map_data': map_data,
                'api_metadata': {
                    'routing_api_used': 'OpenRouteService',
                    'routing_api_calls_made': route_result.api_calls_made,
                    'response_time_seconds': round(response_time, 2)
                }
            }
            
            # Validate response with serializer
            response_serializer = RouteOptimizeResponseSerializer(data=response_data)
            if response_serializer.is_valid():
                logger.info(
                    f"Route optimization complete: {route_result.distance_miles:.1f} miles, "
                    f"{len(fuel_stops_data)} stops, ${optimization_result.total_fuel_cost:.2f} total, "
                    f"{response_time:.2f}s"
                )
                return Response(response_data, status=status.HTTP_200_OK)
            else:
                logger.error(f"Response validation failed: {response_serializer.errors}")
                return Response(response_data, status=status.HTTP_200_OK)
        
        except Exception as e:
            logger.exception(f"Unexpected error in route optimization: {e}")
            return Response(
                {
                    'error': 'server_error',
                    'message': str(e)
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class HealthCheckView(APIView):
    """
    Health check endpoint for the API.
    
    GET /api/health/
    """
    
    def get(self, request):
        """Return health status."""
        from .models import TruckStop
        
        truck_stop_count = TruckStop.objects.count()
        geocoded_count = TruckStop.objects.filter(latitude__isnull=False).count()
        
        return Response({
            'status': 'healthy',
            'truck_stops_loaded': truck_stop_count,
            'truck_stops_geocoded': geocoded_count,
            'vehicle_specs': {
                'max_range_miles': settings.VEHICLE_MAX_RANGE_MILES,
                'fuel_efficiency_mpg': settings.VEHICLE_FUEL_EFFICIENCY_MPG,
                'tank_capacity_gallons': settings.VEHICLE_TANK_CAPACITY_GALLONS
            }
        })

"""
Serializers for the Route Optimizer API.
Handles input validation and output formatting.
"""
from rest_framework import serializers


class RouteOptimizeRequestSerializer(serializers.Serializer):
    """
    Serializer for the route optimization request.
    
    Input:
    {
        "start_location": "City, State" or "Address",
        "end_location": "City, State" or "Address"
    }
    """
    start_location = serializers.CharField(
        max_length=500,
        help_text="Starting location (e.g., 'San Francisco, CA' or full address)"
    )
    end_location = serializers.CharField(
        max_length=500,
        help_text="Destination location (e.g., 'Los Angeles, CA' or full address)"
    )
    
    def validate_start_location(self, value):
        """Validate start location is not empty."""
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Start location cannot be empty")
        return value
    
    def validate_end_location(self, value):
        """Validate end location is not empty."""
        value = value.strip()
        if not value:
            raise serializers.ValidationError("End location cannot be empty")
        return value
    
    def validate(self, data):
        """Cross-field validation."""
        if data['start_location'].lower() == data['end_location'].lower():
            raise serializers.ValidationError(
                "Start and end locations must be different"
            )
        return data


class WaypointSerializer(serializers.Serializer):
    """Serializer for map waypoints."""
    lat = serializers.FloatField()
    lng = serializers.FloatField()
    type = serializers.CharField()
    label = serializers.CharField(required=False, allow_blank=True)


class MapDataSerializer(serializers.Serializer):
    """Serializer for map visualization data."""
    route_polyline = serializers.CharField()
    waypoints = WaypointSerializer(many=True)


class FuelStopSerializer(serializers.Serializer):
    """
    Serializer for individual fuel stops.
    
    Output:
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
    """
    stop_number = serializers.IntegerField()
    truck_stop_name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    fuel_price_per_gallon = serializers.FloatField()
    gallons_purchased = serializers.FloatField()
    cost_at_stop = serializers.FloatField()
    distance_from_start = serializers.FloatField()
    distance_to_next = serializers.FloatField()


class RouteInfoSerializer(serializers.Serializer):
    """
    Serializer for route summary information.
    
    Output:
    {
        "start_location": "San Francisco, CA",
        "end_location": "Los Angeles, CA",
        "total_distance_miles": 380.5,
        "total_fuel_cost_usd": 187.25,
        "fuel_efficiency_mpg": 10,
        "total_fuel_gallons": 38.05
    }
    """
    start_location = serializers.CharField()
    end_location = serializers.CharField()
    total_distance_miles = serializers.FloatField()
    total_fuel_cost_usd = serializers.FloatField()
    fuel_efficiency_mpg = serializers.IntegerField()
    total_fuel_gallons = serializers.FloatField()


class ApiMetadataSerializer(serializers.Serializer):
    """
    Serializer for API metadata.
    
    Output:
    {
        "routing_api_used": "OpenRouteService",
        "routing_api_calls_made": 1,
        "response_time_seconds": 2.4
    }
    """
    routing_api_used = serializers.CharField()
    routing_api_calls_made = serializers.IntegerField()
    response_time_seconds = serializers.FloatField()


class RouteOptimizeResponseSerializer(serializers.Serializer):
    """
    Serializer for the complete route optimization response.
    
    Output:
    {
        "route": { ... },
        "fuel_stops": [ ... ],
        "map_data": { ... },
        "api_metadata": { ... }
    }
    """
    route = RouteInfoSerializer()
    fuel_stops = FuelStopSerializer(many=True)
    map_data = MapDataSerializer()
    api_metadata = ApiMetadataSerializer()


class ErrorResponseSerializer(serializers.Serializer):
    """Serializer for error responses."""
    error = serializers.CharField()
    message = serializers.CharField()
    details = serializers.DictField(required=False)

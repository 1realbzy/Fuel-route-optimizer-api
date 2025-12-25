"""
Map Service - Prepares map data for the API response.
Generates waypoints and ensures proper formatting for frontend visualization.
"""
from typing import List, Tuple, Dict, Any
from dataclasses import dataclass


@dataclass
class Waypoint:
    """Represents a waypoint on the map."""
    lat: float
    lng: float
    waypoint_type: str  # 'start', 'fuel_stop', 'destination'
    label: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'lat': round(self.lat, 6),
            'lng': round(self.lng, 6),
            'type': self.waypoint_type,
            'label': self.label
        }


class MapService:
    """
    Service for generating map visualization data.
    Prepares waypoints and route polylines for the API response.
    """
    
    def generate_map_data(
        self,
        start_coords: Tuple[float, float],
        end_coords: Tuple[float, float],
        fuel_stop_coords: List[Tuple[float, float]],
        route_polyline: str,
        start_label: str = "Start",
        end_label: str = "Destination"
    ) -> Dict[str, Any]:
        """
        Generate map data for the API response.
        
        Args:
            start_coords: (lat, lng) of start location
            end_coords: (lat, lng) of destination
            fuel_stop_coords: List of (lat, lng) for each fuel stop
            route_polyline: Encoded polyline string from routing API
            start_label: Label for start location
            end_label: Label for destination
        
        Returns:
            Dictionary with route_polyline and waypoints list
        """
        waypoints = []
        
        # Add start waypoint
        waypoints.append(Waypoint(
            lat=start_coords[0],
            lng=start_coords[1],
            waypoint_type='start',
            label=start_label
        ))
        
        # Add fuel stop waypoints
        for i, coords in enumerate(fuel_stop_coords, 1):
            waypoints.append(Waypoint(
                lat=coords[0],
                lng=coords[1],
                waypoint_type='fuel_stop',
                label=f'Fuel Stop {i}'
            ))
        
        # Add destination waypoint
        waypoints.append(Waypoint(
            lat=end_coords[0],
            lng=end_coords[1],
            waypoint_type='destination',
            label=end_label
        ))
        
        return {
            'route_polyline': route_polyline,
            'waypoints': [wp.to_dict() for wp in waypoints]
        }
    
    def format_waypoints_for_display(
        self,
        waypoints: List[Waypoint]
    ) -> List[Dict[str, Any]]:
        """
        Format waypoints for display in the API response.
        """
        return [wp.to_dict() for wp in waypoints]

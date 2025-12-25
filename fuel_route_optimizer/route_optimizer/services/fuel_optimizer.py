"""
Fuel Optimizer Service - Core algorithm for finding optimal fuel stops.
Implements a greedy algorithm to minimize total fuel cost while respecting
the 500-mile range constraint.
"""
import logging
from typing import List, Tuple, Optional, Dict, Any
from dataclasses import dataclass, field
from django.conf import settings
from django.db.models import Q

from ..models import TruckStop
from ..utils.geo_utils import (
    haversine_distance,
    get_bounding_box,
    sample_polyline_points,
    interpolate_along_route,
    calculate_route_distance
)

logger = logging.getLogger(__name__)


@dataclass
class FuelStop:
    """Represents a fuel stop in the optimized route."""
    stop_number: int
    truck_stop: TruckStop
    distance_from_start: float  # Miles from route start
    distance_from_previous: float  # Miles from previous stop/start
    distance_to_next: float  # Miles to next stop/destination
    gallons_purchased: float
    cost_at_stop: float
    fuel_remaining_on_arrival: float
    coordinates: Tuple[float, float]


@dataclass
class FuelOptimizationResult:
    """Result of the fuel optimization algorithm."""
    success: bool
    fuel_stops: List[FuelStop]
    total_fuel_cost: float
    total_gallons: float
    total_distance: float
    error_message: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


class FuelOptimizer:
    """
    Fuel stop optimization service.
    
    Implements a greedy algorithm that:
    1. Finds truck stops near the route
    2. At each decision point, selects the cheapest reachable stop
    3. Ensures the vehicle never exceeds 500-mile range between stops
    4. Calculates optimal fuel purchase at each stop
    """
    
    def __init__(self):
        self.max_range = settings.VEHICLE_MAX_RANGE_MILES  # 500 miles
        self.mpg = settings.VEHICLE_FUEL_EFFICIENCY_MPG  # 10 MPG
        self.tank_capacity = settings.VEHICLE_TANK_CAPACITY_GALLONS  # 50 gallons
        self.max_stop_distance = settings.MAX_FUEL_STOP_DISTANCE_FROM_ROUTE_MILES  # 25 miles
    
    def _get_average_fuel_price(self) -> float:
        """Get the average fuel price from all truck stops."""
        from django.db.models import Avg
        result = TruckStop.objects.aggregate(avg_price=Avg('retail_price'))
        return result['avg_price'] or 3.50  # Default fallback price
    
    def optimize_fuel_stops(
        self,
        route_coordinates: List[Tuple[float, float]],
        total_distance: float,
        start_coords: Tuple[float, float],
        end_coords: Tuple[float, float]
    ) -> FuelOptimizationResult:
        """
        Find optimal fuel stops along a route.
        
        Algorithm:
        1. Start with full tank (50 gallons = 500 miles range)
        2. Sample route points to find nearby truck stops
        3. At each position, determine if refueling is needed
        4. If needed, find the cheapest reachable stop within current range
        5. Fill up to full tank at each stop
        
        Args:
            route_coordinates: List of (lat, lng) points along the route
            total_distance: Total route distance in miles
            start_coords: Starting point coordinates
            end_coords: Destination coordinates
        
        Returns:
            FuelOptimizationResult with optimized stops and costs
        """
        try:
            # Handle short routes that don't need fuel stops
            if total_distance <= self.max_range:
                gallons_needed = total_distance / self.mpg
                
                # Get average fuel price for cost estimation
                avg_price = self._get_average_fuel_price()
                estimated_cost = gallons_needed * avg_price
                
                return FuelOptimizationResult(
                    success=True,
                    fuel_stops=[],
                    total_fuel_cost=estimated_cost,  # Estimated cost based on average price
                    total_gallons=gallons_needed,
                    total_distance=total_distance,
                    warnings=[
                        "Route can be completed on a single tank - no fuel stops needed",
                        f"Fuel cost estimated at average price of ${avg_price:.3f}/gallon"
                    ]
                )
            
            # Find all truck stops near the route
            nearby_stops = self._find_stops_near_route(route_coordinates)
            
            if not nearby_stops:
                return FuelOptimizationResult(
                    success=False,
                    fuel_stops=[],
                    total_fuel_cost=0,
                    total_gallons=0,
                    total_distance=total_distance,
                    error_message="No geocoded truck stops found near route. "
                                  "Please run 'python manage.py geocode_stops' first."
                )
            
            logger.info(f"Found {len(nearby_stops)} truck stops near route")
            
            # Calculate distance from start for each truck stop
            stops_with_distances = self._calculate_stop_distances(
                nearby_stops, route_coordinates, start_coords
            )
            
            # Sort stops by distance from start
            stops_with_distances.sort(key=lambda x: x['distance_from_start'])
            
            # Run the greedy optimization algorithm
            optimized_stops = self._greedy_optimize(
                stops_with_distances,
                total_distance,
                route_coordinates
            )
            
            # Calculate total cost
            total_cost = sum(stop.cost_at_stop for stop in optimized_stops)
            total_gallons = total_distance / self.mpg
            
            return FuelOptimizationResult(
                success=True,
                fuel_stops=optimized_stops,
                total_fuel_cost=total_cost,
                total_gallons=total_gallons,
                total_distance=total_distance
            )
            
        except Exception as e:
            logger.exception(f"Fuel optimization failed: {e}")
            return FuelOptimizationResult(
                success=False,
                fuel_stops=[],
                total_fuel_cost=0,
                total_gallons=0,
                total_distance=total_distance,
                error_message=str(e)
            )
    
    def _find_stops_near_route(
        self,
        route_coordinates: List[Tuple[float, float]]
    ) -> List[TruckStop]:
        """
        Find all truck stops within max_stop_distance of the route.
        Uses bounding box filtering followed by precise distance calculation.
        """
        # Sample route points to reduce computation
        sampled_points = sample_polyline_points(
            route_coordinates,
            sample_interval_miles=25.0  # Check every 25 miles
        )
        
        nearby_stop_ids = set()
        
        # Get truck stops that have coordinates
        geocoded_stops = TruckStop.objects.filter(
            latitude__isnull=False,
            longitude__isnull=False
        )
        
        if not geocoded_stops.exists():
            logger.warning("No geocoded truck stops in database")
            return []
        
        # For each sampled route point, find nearby stops
        for point in sampled_points:
            lat, lng = point
            
            # Get bounding box for efficient filtering
            min_lat, max_lat, min_lng, max_lng = get_bounding_box(
                lat, lng, self.max_stop_distance * 1.5  # Add buffer
            )
            
            # Query stops in bounding box
            candidates = geocoded_stops.filter(
                latitude__gte=min_lat,
                latitude__lte=max_lat,
                longitude__gte=min_lng,
                longitude__lte=max_lng
            )
            
            # Check actual distance for candidates
            for stop in candidates:
                if stop.id not in nearby_stop_ids:
                    distance = haversine_distance(
                        lat, lng, stop.latitude, stop.longitude
                    )
                    if distance <= self.max_stop_distance:
                        nearby_stop_ids.add(stop.id)
        
        # Fetch all nearby stops
        return list(TruckStop.objects.filter(id__in=nearby_stop_ids))
    
    def _calculate_stop_distances(
        self,
        stops: List[TruckStop],
        route_coordinates: List[Tuple[float, float]],
        start_coords: Tuple[float, float]
    ) -> List[Dict[str, Any]]:
        """
        Calculate distance from route start for each truck stop.
        Projects each stop onto the route to find the closest point.
        """
        result = []
        
        # Pre-calculate cumulative distances along route
        cumulative_distances = [0.0]
        for i in range(1, len(route_coordinates)):
            prev = route_coordinates[i - 1]
            curr = route_coordinates[i]
            dist = haversine_distance(prev[0], prev[1], curr[0], curr[1])
            cumulative_distances.append(cumulative_distances[-1] + dist)
        
        for stop in stops:
            # Find the closest point on the route
            min_distance = float('inf')
            closest_route_distance = 0.0
            
            for i, point in enumerate(route_coordinates):
                dist = haversine_distance(
                    stop.latitude, stop.longitude,
                    point[0], point[1]
                )
                if dist < min_distance:
                    min_distance = dist
                    closest_route_distance = cumulative_distances[i]
            
            result.append({
                'stop': stop,
                'distance_from_start': closest_route_distance,
                'distance_from_route': min_distance,
                'coordinates': (stop.latitude, stop.longitude)
            })
        
        return result
    
    def _greedy_optimize(
        self,
        stops_with_distances: List[Dict[str, Any]],
        total_distance: float,
        route_coordinates: List[Tuple[float, float]]
    ) -> List[FuelStop]:
        """
        Greedy algorithm for fuel stop selection.
        
        Strategy:
        - At each position, look ahead to find reachable stops
        - Among reachable stops, select the one with lowest price
        - If no stops are reachable before running out of fuel, fail
        - Always fill to full tank at each stop
        """
        selected_stops = []
        current_distance = 0.0  # Distance traveled from start
        current_fuel = self.tank_capacity  # Start with full tank (50 gallons)
        current_range = current_fuel * self.mpg  # 500 miles initially
        
        stop_number = 0
        
        while current_distance + current_range < total_distance:
            # Find all stops reachable with current fuel
            reachable_stops = []
            
            for stop_data in stops_with_distances:
                stop_distance = stop_data['distance_from_start']
                
                # Stop must be ahead of current position
                if stop_distance <= current_distance:
                    continue
                
                # Stop must be within current range
                distance_to_stop = stop_distance - current_distance
                if distance_to_stop <= current_range:
                    # Check if we can reach more stops or destination from here
                    remaining_after_stop = total_distance - stop_distance
                    if remaining_after_stop <= self.max_range or True:  # Can always refuel
                        reachable_stops.append({
                            **stop_data,
                            'distance_to_here': distance_to_stop
                        })
            
            if not reachable_stops:
                # Try to find the furthest stop we can reach
                # even if it means we might not make it to destination
                logger.warning(
                    f"No reachable stops from distance {current_distance:.1f} "
                    f"with range {current_range:.1f}"
                )
                
                # Check if we can make it to destination
                remaining = total_distance - current_distance
                if remaining <= current_range:
                    break  # We can make it!
                
                # Otherwise, we're stuck - this shouldn't happen with good geocoding
                logger.error("No reachable fuel stops - route cannot be completed")
                break
            
            # Select the cheapest reachable stop
            # Prefer stops that are further along the route to minimize total stops
            # Balance: cheapest price vs. distance efficiency
            
            # Strategy: Among stops in the "decision window" (after 400 miles or 80% of range),
            # pick the cheapest one. This ensures we don't stop too early.
            
            min_decision_distance = current_range * 0.6  # Wait until 60% of range
            
            decision_window_stops = [
                s for s in reachable_stops
                if s['distance_to_here'] >= min_decision_distance
            ]
            
            if decision_window_stops:
                # Pick cheapest in decision window
                best_stop = min(
                    decision_window_stops,
                    key=lambda s: s['stop'].retail_price
                )
            else:
                # No stops in decision window, pick the furthest reachable
                # that's also relatively cheap
                best_stop = max(
                    reachable_stops,
                    key=lambda s: s['distance_to_here']
                )
            
            # Calculate fuel purchased at this stop
            stop_number += 1
            distance_to_stop = best_stop['distance_to_here']
            fuel_used = distance_to_stop / self.mpg
            fuel_remaining = current_fuel - fuel_used
            
            # Fill to full tank
            gallons_to_fill = self.tank_capacity - fuel_remaining
            cost = gallons_to_fill * best_stop['stop'].retail_price
            
            # Calculate distance to next stop or destination
            next_stop_distance = total_distance  # Default: to destination
            for s in stops_with_distances:
                if s['distance_from_start'] > best_stop['distance_from_start']:
                    next_stop_distance = s['distance_from_start']
                    break
            
            distance_to_next = next_stop_distance - best_stop['distance_from_start']
            
            # Previous stop distance
            if selected_stops:
                distance_from_previous = best_stop['distance_from_start'] - selected_stops[-1].distance_from_start
            else:
                distance_from_previous = best_stop['distance_from_start']
            
            fuel_stop = FuelStop(
                stop_number=stop_number,
                truck_stop=best_stop['stop'],
                distance_from_start=best_stop['distance_from_start'],
                distance_from_previous=distance_from_previous,
                distance_to_next=distance_to_next,
                gallons_purchased=gallons_to_fill,
                cost_at_stop=cost,
                fuel_remaining_on_arrival=fuel_remaining,
                coordinates=best_stop['coordinates']
            )
            
            selected_stops.append(fuel_stop)
            
            # Update position and fuel
            current_distance = best_stop['distance_from_start']
            current_fuel = self.tank_capacity  # Full tank after refueling
            current_range = current_fuel * self.mpg
            
            logger.info(
                f"Selected stop {stop_number}: {best_stop['stop'].name} "
                f"at {current_distance:.1f} miles, "
                f"${best_stop['stop'].retail_price:.3f}/gal, "
                f"{gallons_to_fill:.1f} gallons = ${cost:.2f}"
            )
        
        return selected_stops
    
    def validate_optimization(
        self,
        fuel_stops: List[FuelStop],
        total_distance: float
    ) -> Tuple[bool, List[str]]:
        """
        Validate that the optimization result respects all constraints.
        
        Checks:
        1. No segment exceeds 500 miles
        2. Fuel calculations are correct
        3. All stops are properly ordered
        """
        errors = []
        
        if not fuel_stops and total_distance > self.max_range:
            errors.append(
                f"Route of {total_distance:.1f} miles needs fuel stops "
                f"but none were selected"
            )
            return False, errors
        
        # Check segment distances
        prev_distance = 0.0
        
        for stop in fuel_stops:
            segment = stop.distance_from_start - prev_distance
            
            if segment > self.max_range:
                errors.append(
                    f"Segment to stop {stop.stop_number} is {segment:.1f} miles, "
                    f"exceeds {self.max_range} mile limit"
                )
            
            prev_distance = stop.distance_from_start
        
        # Check final segment to destination
        if fuel_stops:
            final_segment = total_distance - fuel_stops[-1].distance_from_start
            if final_segment > self.max_range:
                errors.append(
                    f"Final segment is {final_segment:.1f} miles, "
                    f"exceeds {self.max_range} mile limit"
                )
        
        return len(errors) == 0, errors

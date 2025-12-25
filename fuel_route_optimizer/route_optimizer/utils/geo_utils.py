"""
Geographic utility functions for distance calculations and spatial queries.
"""
import math
from typing import List, Tuple, Optional


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance between two points on Earth using Haversine formula.
    
    Args:
        lat1: Latitude of first point in degrees
        lon1: Longitude of first point in degrees
        lat2: Latitude of second point in degrees
        lon2: Longitude of second point in degrees
    
    Returns:
        Distance in miles
    """
    R = 3959  # Earth's radius in miles
    
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a))
    
    return R * c


def point_to_line_distance(
    point: Tuple[float, float],
    line_start: Tuple[float, float],
    line_end: Tuple[float, float]
) -> float:
    """
    Calculate the perpendicular distance from a point to a line segment.
    Uses spherical geometry approximation.
    
    Args:
        point: (lat, lng) of the point
        line_start: (lat, lng) of line segment start
        line_end: (lat, lng) of line segment end
    
    Returns:
        Distance in miles
    """
    lat, lng = point
    lat1, lng1 = line_start
    lat2, lng2 = line_end
    
    # Distance from point to both endpoints
    d1 = haversine_distance(lat, lng, lat1, lng1)
    d2 = haversine_distance(lat, lng, lat2, lng2)
    
    # Distance of the line segment
    d_line = haversine_distance(lat1, lng1, lat2, lng2)
    
    if d_line == 0:
        return d1
    
    # Find the closest point on the line segment
    # Using projection formula
    t = max(0, min(1, (
        (lat - lat1) * (lat2 - lat1) + (lng - lng1) * (lng2 - lng1)
    ) / ((lat2 - lat1)**2 + (lng2 - lng1)**2 + 0.0001)))
    
    proj_lat = lat1 + t * (lat2 - lat1)
    proj_lng = lng1 + t * (lng2 - lng1)
    
    return haversine_distance(lat, lng, proj_lat, proj_lng)


def get_bounding_box(
    lat: float,
    lng: float,
    distance_miles: float
) -> Tuple[float, float, float, float]:
    """
    Calculate a bounding box around a point for spatial queries.
    
    Args:
        lat: Center latitude
        lng: Center longitude
        distance_miles: Distance from center in miles
    
    Returns:
        Tuple of (min_lat, max_lat, min_lng, max_lng)
    """
    # Approximate degrees per mile at given latitude
    lat_per_mile = 1 / 69.0
    lng_per_mile = 1 / (69.0 * math.cos(math.radians(lat)))
    
    delta_lat = distance_miles * lat_per_mile
    delta_lng = distance_miles * lng_per_mile
    
    return (
        lat - delta_lat,
        lat + delta_lat,
        lng - delta_lng,
        lng + delta_lng
    )


def decode_polyline(polyline_str: str) -> List[Tuple[float, float]]:
    """
    Decode a Google-style encoded polyline string to a list of coordinates.
    
    Args:
        polyline_str: Encoded polyline string
    
    Returns:
        List of (latitude, longitude) tuples
    """
    try:
        import polyline
        decoded = polyline.decode(polyline_str)
        return decoded  # Returns list of (lat, lng) tuples
    except ImportError:
        # Manual decoding if polyline library not available
        return _decode_polyline_manual(polyline_str)


def _decode_polyline_manual(polyline_str: str) -> List[Tuple[float, float]]:
    """
    Manual polyline decoding implementation.
    """
    index = 0
    lat = 0
    lng = 0
    coordinates = []
    
    while index < len(polyline_str):
        # Decode latitude
        shift = 0
        result = 0
        
        while True:
            b = ord(polyline_str[index]) - 63
            index += 1
            result |= (b & 0x1f) << shift
            shift += 5
            if b < 0x20:
                break
        
        dlat = ~(result >> 1) if result & 1 else result >> 1
        lat += dlat
        
        # Decode longitude
        shift = 0
        result = 0
        
        while True:
            b = ord(polyline_str[index]) - 63
            index += 1
            result |= (b & 0x1f) << shift
            shift += 5
            if b < 0x20:
                break
        
        dlng = ~(result >> 1) if result & 1 else result >> 1
        lng += dlng
        
        coordinates.append((lat / 1e5, lng / 1e5))
    
    return coordinates


def encode_polyline(coordinates: List[Tuple[float, float]]) -> str:
    """
    Encode a list of coordinates to a Google-style polyline string.
    
    Args:
        coordinates: List of (latitude, longitude) tuples
    
    Returns:
        Encoded polyline string
    """
    try:
        import polyline
        return polyline.encode(coordinates)
    except ImportError:
        return _encode_polyline_manual(coordinates)


def _encode_polyline_manual(coordinates: List[Tuple[float, float]]) -> str:
    """
    Manual polyline encoding implementation.
    """
    result = []
    prev_lat = 0
    prev_lng = 0
    
    for lat, lng in coordinates:
        lat_int = int(round(lat * 1e5))
        lng_int = int(round(lng * 1e5))
        
        d_lat = lat_int - prev_lat
        d_lng = lng_int - prev_lng
        
        prev_lat = lat_int
        prev_lng = lng_int
        
        for v in [d_lat, d_lng]:
            v = ~(v << 1) if v < 0 else v << 1
            
            while v >= 0x20:
                result.append(chr((0x20 | (v & 0x1f)) + 63))
                v >>= 5
            
            result.append(chr(v + 63))
    
    return ''.join(result)


def sample_polyline_points(
    coordinates: List[Tuple[float, float]],
    sample_interval_miles: float = 50.0
) -> List[Tuple[float, float]]:
    """
    Sample points from a polyline at regular distance intervals.
    Used to reduce the number of points for spatial queries.
    
    Args:
        coordinates: List of (lat, lng) tuples
        sample_interval_miles: Distance between sampled points
    
    Returns:
        Sampled list of coordinates
    """
    if len(coordinates) < 2:
        return coordinates
    
    sampled = [coordinates[0]]
    accumulated_distance = 0.0
    
    for i in range(1, len(coordinates)):
        prev_point = coordinates[i - 1]
        curr_point = coordinates[i]
        
        segment_distance = haversine_distance(
            prev_point[0], prev_point[1],
            curr_point[0], curr_point[1]
        )
        
        accumulated_distance += segment_distance
        
        if accumulated_distance >= sample_interval_miles:
            sampled.append(curr_point)
            accumulated_distance = 0.0
    
    # Always include the last point
    if sampled[-1] != coordinates[-1]:
        sampled.append(coordinates[-1])
    
    return sampled


def interpolate_along_route(
    coordinates: List[Tuple[float, float]],
    distance_miles: float
) -> Optional[Tuple[float, float]]:
    """
    Find the point along a route at a given distance from the start.
    
    Args:
        coordinates: List of (lat, lng) tuples defining the route
        distance_miles: Distance from start in miles
    
    Returns:
        (lat, lng) tuple at the specified distance, or None if distance exceeds route
    """
    if not coordinates:
        return None
    
    if distance_miles <= 0:
        return coordinates[0]
    
    accumulated = 0.0
    
    for i in range(1, len(coordinates)):
        prev = coordinates[i - 1]
        curr = coordinates[i]
        
        segment_dist = haversine_distance(
            prev[0], prev[1], curr[0], curr[1]
        )
        
        if accumulated + segment_dist >= distance_miles:
            # Interpolate within this segment
            ratio = (distance_miles - accumulated) / segment_dist if segment_dist > 0 else 0
            
            lat = prev[0] + ratio * (curr[0] - prev[0])
            lng = prev[1] + ratio * (curr[1] - prev[1])
            
            return (lat, lng)
        
        accumulated += segment_dist
    
    # Distance exceeds route length, return last point
    return coordinates[-1]


def calculate_route_distance(coordinates: List[Tuple[float, float]]) -> float:
    """
    Calculate total distance along a route defined by coordinates.
    
    Args:
        coordinates: List of (lat, lng) tuples
    
    Returns:
        Total distance in miles
    """
    total = 0.0
    
    for i in range(1, len(coordinates)):
        total += haversine_distance(
            coordinates[i - 1][0], coordinates[i - 1][1],
            coordinates[i][0], coordinates[i][1]
        )
    
    return total

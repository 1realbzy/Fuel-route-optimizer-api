"""
Management command to geocode truck stops.
Uses Nominatim (free) or OpenRouteService for geocoding.
"""
import time
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from route_optimizer.models import TruckStop
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
import requests


class Command(BaseCommand):
    help = 'Geocode truck stops to get latitude/longitude coordinates'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--limit',
            type=int,
            default=None,
            help='Limit number of stops to geocode (default: all)'
        )
        parser.add_argument(
            '--states',
            type=str,
            default=None,
            help='Comma-separated list of state codes to geocode (e.g., CA,NV,AZ)'
        )
        parser.add_argument(
            '--delay',
            type=float,
            default=1.0,
            help='Delay between geocoding requests in seconds (default: 1.0)'
        )
        parser.add_argument(
            '--service',
            type=str,
            choices=['nominatim', 'openrouteservice'],
            default='nominatim',
            help='Geocoding service to use (default: nominatim)'
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Re-geocode stops that already have coordinates'
        )
    
    def handle(self, *args, **options):
        limit = options['limit']
        states = options['states']
        delay = options['delay']
        service = options['service']
        force = options['force']
        
        # Build queryset
        queryset = TruckStop.objects.all()
        
        if not force:
            queryset = queryset.filter(latitude__isnull=True)
        
        if states:
            state_list = [s.strip().upper() for s in states.split(',')]
            queryset = queryset.filter(state__in=state_list)
            self.stdout.write(f'Filtering to states: {state_list}')
        
        if limit:
            queryset = queryset[:limit]
        
        stops_to_geocode = list(queryset)
        total = len(stops_to_geocode)
        
        if total == 0:
            self.stdout.write(self.style.WARNING('No stops to geocode'))
            return
        
        self.stdout.write(f'Geocoding {total} truck stops using {service}...')
        
        # Initialize geocoder
        if service == 'nominatim':
            geocoder = self._get_nominatim_geocoder()
        else:
            geocoder = None  # OpenRouteService uses direct API calls
        
        success_count = 0
        fail_count = 0
        
        for i, stop in enumerate(stops_to_geocode, 1):
            try:
                if service == 'nominatim':
                    lat, lng = self._geocode_nominatim(geocoder, stop)
                else:
                    lat, lng = self._geocode_openrouteservice(stop)
                
                if lat and lng:
                    stop.latitude = lat
                    stop.longitude = lng
                    stop.save(update_fields=['latitude', 'longitude'])
                    success_count += 1
                    self.stdout.write(
                        f'[{i}/{total}] ✓ {stop.name} ({stop.city}, {stop.state}): '
                        f'{lat:.6f}, {lng:.6f}'
                    )
                else:
                    fail_count += 1
                    self.stdout.write(
                        self.style.WARNING(
                            f'[{i}/{total}] ✗ {stop.name} ({stop.city}, {stop.state}): '
                            f'No coordinates found'
                        )
                    )
                
                # Rate limiting
                time.sleep(delay)
                
            except (GeocoderTimedOut, GeocoderServiceError) as e:
                fail_count += 1
                self.stdout.write(
                    self.style.ERROR(
                        f'[{i}/{total}] ✗ {stop.name}: Geocoding error - {e}'
                    )
                )
                time.sleep(delay * 2)  # Extra delay on error
            
            except Exception as e:
                fail_count += 1
                self.stdout.write(
                    self.style.ERROR(
                        f'[{i}/{total}] ✗ {stop.name}: Unexpected error - {e}'
                    )
                )
        
        # Summary
        geocoded_total = TruckStop.objects.filter(latitude__isnull=False).count()
        self.stdout.write(
            self.style.SUCCESS(
                f'\nGeocoding complete! '
                f'Success: {success_count}, Failed: {fail_count}, '
                f'Total geocoded in DB: {geocoded_total}'
            )
        )
    
    def _get_nominatim_geocoder(self):
        """Initialize Nominatim geocoder."""
        return Nominatim(
            user_agent="fuel_route_optimizer_django_app",
            timeout=10
        )
    
    def _geocode_nominatim(self, geocoder, stop):
        """Geocode using Nominatim (free, no API key needed)."""
        # Try full address first
        full_address = f"{stop.address}, {stop.city}, {stop.state}, USA"
        location = geocoder.geocode(full_address)
        
        if location:
            return location.latitude, location.longitude
        
        # Fallback to city, state
        city_state = f"{stop.city}, {stop.state}, USA"
        location = geocoder.geocode(city_state)
        
        if location:
            return location.latitude, location.longitude
        
        return None, None
    
    def _geocode_openrouteservice(self, stop):
        """Geocode using OpenRouteService API."""
        api_key = settings.OPENROUTESERVICE_API_KEY
        
        if not api_key:
            raise CommandError(
                'OPENROUTESERVICE_API_KEY not set in environment'
            )
        
        url = f"{settings.OPENROUTESERVICE_BASE_URL}/geocode/search"
        
        # Try full address
        full_address = f"{stop.address}, {stop.city}, {stop.state}, USA"
        
        params = {
            'api_key': api_key,
            'text': full_address,
            'boundary.country': 'US',
            'size': 1
        }
        
        response = requests.get(url, params=params, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            if data.get('features'):
                coords = data['features'][0]['geometry']['coordinates']
                return coords[1], coords[0]  # lat, lng
        
        return None, None

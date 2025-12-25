"""
URL configuration for fuel_route_optimizer project.
"""
from django.contrib import admin
from django.urls import path, include
from rest_framework.views import APIView
from rest_framework.response import Response


class APIRootView(APIView):
    """
    Fuel Route Optimizer API
    
    This API calculates optimal fuel stops for cross-country routes in the USA.
    
    **Endpoints:**
    - `GET /api/health/` - Health check and system status
    - `POST /api/route/optimize/` - Calculate optimal fuel stops
    
    **Vehicle Specs:**
    - Max Range: 500 miles
    - Fuel Efficiency: 10 MPG
    - Tank Capacity: 50 gallons
    """
    
    def get(self, request):
        return Response({
            'name': 'Fuel Route Optimizer API',
            'version': '1.0.0',
            'description': 'Calculates optimal fuel stops for cross-country routes in the USA',
            'endpoints': {
                'health': {
                    'url': '/api/health/',
                    'method': 'GET',
                    'description': 'Health check and system status'
                },
                'route_optimize': {
                    'url': '/api/route/optimize/',
                    'method': 'POST',
                    'description': 'Calculate optimal fuel stops for a route',
                    'example_body': {
                        'start_location': 'Los Angeles, CA',
                        'end_location': 'New York, NY'
                    }
                }
            },
            'vehicle_specs': {
                'max_range_miles': 500,
                'fuel_efficiency_mpg': 10,
                'tank_capacity_gallons': 50
            }
        })


urlpatterns = [
    path('', APIRootView.as_view(), name='api-root'),
    path('admin/', admin.site.urls),
    path('api/', include('route_optimizer.urls')),
]

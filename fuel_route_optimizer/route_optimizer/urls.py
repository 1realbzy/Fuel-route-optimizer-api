"""
URL configuration for the Route Optimizer app.
"""
from django.urls import path
from .views import RouteOptimizeView, HealthCheckView

urlpatterns = [
    path('route/optimize/', RouteOptimizeView.as_view(), name='route-optimize'),
    path('health/', HealthCheckView.as_view(), name='health-check'),
]

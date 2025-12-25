"""
Django Admin configuration for Route Optimizer.
"""
from django.contrib import admin
from .models import TruckStop


@admin.register(TruckStop)
class TruckStopAdmin(admin.ModelAdmin):
    """Admin interface for TruckStop model."""
    
    list_display = [
        'name', 'city', 'state', 'retail_price', 
        'is_geocoded', 'opis_id'
    ]
    list_filter = ['state']
    search_fields = ['name', 'city', 'address', 'opis_id']
    ordering = ['state', 'city', 'name']
    
    readonly_fields = ['created_at', 'updated_at']
    
    fieldsets = [
        ('Basic Information', {
            'fields': ['opis_id', 'name', 'address', 'city', 'state']
        }),
        ('Pricing', {
            'fields': ['rack_id', 'retail_price']
        }),
        ('Geolocation', {
            'fields': ['latitude', 'longitude']
        }),
        ('Metadata', {
            'fields': ['created_at', 'updated_at'],
            'classes': ['collapse']
        }),
    ]
    
    def is_geocoded(self, obj):
        """Display whether truck stop has coordinates."""
        return obj.has_coordinates
    is_geocoded.boolean = True
    is_geocoded.short_description = 'Geocoded'

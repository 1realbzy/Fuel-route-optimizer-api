"""
Models for the Route Optimizer application.
Contains the TruckStop model for storing fuel price data from CSV.
"""
from django.db import models


class TruckStop(models.Model):
    """
    Represents a truck stop with fuel price information.
    Data loaded from fuel-prices-for-be-assessment.csv.
    After cleaning: unique USA truck stops only (duplicates merged, non-USA removed).
    """
    # CSV Fields
    opis_id = models.IntegerField(
        unique=True,  # Enforce uniqueness at DB level
        db_index=True,
        help_text="OPIS Truckstop ID from CSV (unique identifier)"
    )
    name = models.CharField(
        max_length=255,
        help_text="Truckstop Name from CSV"
    )
    address = models.CharField(
        max_length=500,
        help_text="Street address from CSV"
    )
    city = models.CharField(
        max_length=100,
        db_index=True,
        help_text="City from CSV"
    )
    state = models.CharField(
        max_length=2,
        db_index=True,
        help_text="State code (2 letters) from CSV"
    )
    rack_id = models.IntegerField(
        help_text="Rack ID from CSV"
    )
    retail_price = models.FloatField(
        db_index=True,
        help_text="Retail Price per gallon in USD from CSV"
    )
    
    # Geocoded coordinates (populated via geocoding service)
    latitude = models.FloatField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Latitude coordinate (geocoded)"
    )
    longitude = models.FloatField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Longitude coordinate (geocoded)"
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'truck_stops'
        verbose_name = 'Truck Stop'
        verbose_name_plural = 'Truck Stops'
        ordering = ['state', 'city', 'name']
        indexes = [
            models.Index(fields=['state', 'city']),
            models.Index(fields=['retail_price']),
            models.Index(fields=['latitude', 'longitude']),
        ]
    
    def __str__(self):
        return f"{self.name} - {self.city}, {self.state} (${self.retail_price:.2f}/gal)"
    
    @property
    def has_coordinates(self):
        """Check if the truck stop has been geocoded."""
        return self.latitude is not None and self.longitude is not None
    
    @property
    def full_address(self):
        """Get full address string for geocoding."""
        return f"{self.address}, {self.city}, {self.state}, USA"

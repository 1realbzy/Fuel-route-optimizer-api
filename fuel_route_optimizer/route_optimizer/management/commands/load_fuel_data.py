"""
Management command to load fuel price data from CSV file.
Implements data cleaning: USA-only filtering and deduplication.

Raw CSV contains 8,151 rows with:
- Duplicate OPIS IDs (same stop listed for different fuel types)
- Non-USA locations (Canadian provinces like AB, BC, ON, etc.)

After cleaning: unique USA truck stops only with minimum price per location.
"""
import csv
import os
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from route_optimizer.models import TruckStop


# Valid US state and territory codes (50 states + DC + territories)
US_STATE_CODES = {
    'AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'FL', 'GA',
    'HI', 'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD',
    'MA', 'MI', 'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ',
    'NM', 'NY', 'NC', 'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC',
    'SD', 'TN', 'TX', 'UT', 'VT', 'VA', 'WA', 'WV', 'WI', 'WY',
    'DC',  # District of Columbia
    'PR', 'VI', 'GU', 'AS', 'MP'  # US territories
}


class Command(BaseCommand):
    help = 'Load fuel price data from CSV with USA-only filtering and deduplication'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--csv-file',
            type=str,
            default=None,
            help='Path to the CSV file (default: fuel-prices-for-be-assessment.csv in parent directory)'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be loaded without actually loading'
        )
    
    def handle(self, *args, **options):
        csv_file = options['csv_file']
        dry_run = options['dry_run']
        
        # Default CSV file path (parent directory of the project)
        if csv_file is None:
            csv_file = os.path.join(
                settings.BASE_DIR.parent,
                'fuel-prices-for-be-assessment.csv'
            )
        
        # Check if file exists
        if not os.path.exists(csv_file):
            raise CommandError(f'CSV file not found: {csv_file}')
        
        self.stdout.write(f'Loading fuel data from: {csv_file}')
        self.stdout.write('Applying data cleaning: USA-only + deduplication\n')
        
        # Statistics
        total_rows = 0
        non_usa_dropped = 0
        parse_errors = 0
        
        # Dictionary to hold unique stops by OPIS ID
        # Key: opis_id, Value: dict with stop data and min price
        unique_stops = {}
        
        # ===== PHASE 1: Read and clean data =====
        self.stdout.write(self.style.HTTP_INFO('Phase 1: Reading and cleaning CSV...'))
        
        with open(csv_file, 'r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            
            for row in reader:
                total_rows += 1
                
                try:
                    state = row['State'].strip().upper()
                    
                    # Filter: USA only
                    if state not in US_STATE_CODES:
                        non_usa_dropped += 1
                        continue
                    
                    opis_id = int(row['OPIS Truckstop ID'])
                    retail_price = float(row['Retail Price'])
                    
                    # Deduplicate by OPIS ID, keeping minimum price
                    if opis_id in unique_stops:
                        # Keep the minimum price for this location
                        if retail_price < unique_stops[opis_id]['retail_price']:
                            unique_stops[opis_id]['retail_price'] = retail_price
                    else:
                        # New unique stop
                        unique_stops[opis_id] = {
                            'opis_id': opis_id,
                            'name': row['Truckstop Name'].strip(),
                            'address': row['Address'].strip(),
                            'city': row['City'].strip(),
                            'state': state,
                            'rack_id': int(row['Rack ID']),
                            'retail_price': retail_price,
                        }
                        
                except (ValueError, KeyError) as e:
                    parse_errors += 1
                    if parse_errors <= 5:  # Only show first 5 errors
                        self.stdout.write(
                            self.style.WARNING(f'Parse error in row {total_rows}: {e}')
                        )
        
        # Calculate statistics
        usa_rows_kept = total_rows - non_usa_dropped - parse_errors
        duplicates_dropped = usa_rows_kept - len(unique_stops)
        unique_stops_count = len(unique_stops)
        
        # ===== PHASE 2: Print summary =====
        self.stdout.write('')
        self.stdout.write(self.style.HTTP_INFO('=' * 50))
        self.stdout.write(self.style.HTTP_INFO('DATA CLEANING SUMMARY'))
        self.stdout.write(self.style.HTTP_INFO('=' * 50))
        self.stdout.write(f'Total rows in CSV:        {total_rows:,}')
        self.stdout.write(f'Non-USA rows dropped:     {non_usa_dropped:,}')
        self.stdout.write(f'Parse errors:             {parse_errors:,}')
        self.stdout.write(f'USA rows kept:            {usa_rows_kept:,}')
        self.stdout.write(f'Duplicates merged:        {duplicates_dropped:,}')
        self.stdout.write(self.style.SUCCESS(f'Unique USA stops:         {unique_stops_count:,}'))
        self.stdout.write(self.style.HTTP_INFO('=' * 50))
        
        if dry_run:
            self.stdout.write(self.style.WARNING('\nDRY RUN - No data was loaded'))
            return
        
        # ===== PHASE 3: Load into database (idempotent) =====
        self.stdout.write(self.style.HTTP_INFO('\nPhase 2: Loading into database...'))
        
        # Truncate and reload approach (simplest, cleanest)
        deleted_count = TruckStop.objects.all().delete()[0]
        if deleted_count:
            self.stdout.write(f'Cleared {deleted_count:,} existing records')
        
        # Bulk create all unique stops
        truck_stops = [
            TruckStop(**data) for data in unique_stops.values()
        ]
        
        # Batch insert for performance
        batch_size = 500
        for i in range(0, len(truck_stops), batch_size):
            batch = truck_stops[i:i + batch_size]
            TruckStop.objects.bulk_create(batch)
            self.stdout.write(f'  Loaded {min(i + batch_size, len(truck_stops)):,} / {len(truck_stops):,}')
        
        final_count = TruckStop.objects.count()
        
        # ===== PHASE 4: Verification =====
        self.stdout.write('')
        self.stdout.write(self.style.HTTP_INFO('=' * 50))
        self.stdout.write(self.style.SUCCESS('LOAD COMPLETE'))
        self.stdout.write(self.style.HTTP_INFO('=' * 50))
        self.stdout.write(f'Truck stops in database:  {final_count:,}')
        
        # Show state distribution (top 10)
        self.stdout.write('\nTop 10 states by truck stop count:')
        from django.db.models import Count
        states = TruckStop.objects.values('state').annotate(
            count=Count('id')
        ).order_by('-count')[:10]
        for state in states:
            self.stdout.write(f"  {state['state']}: {state['count']:,} stops")
        
        # Price statistics
        from django.db.models import Avg, Min, Max
        price_stats = TruckStop.objects.aggregate(
            avg_price=Avg('retail_price'),
            min_price=Min('retail_price'),
            max_price=Max('retail_price')
        )
        self.stdout.write('\nFuel price statistics:')
        self.stdout.write(f"  Min: ${price_stats['min_price']:.2f}/gal")
        self.stdout.write(f"  Avg: ${price_stats['avg_price']:.2f}/gal")
        self.stdout.write(f"  Max: ${price_stats['max_price']:.2f}/gal")
        
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('✓ Data cleaning and loading complete!'))

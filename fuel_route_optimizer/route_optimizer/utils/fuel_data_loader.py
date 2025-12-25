"""
Utility functions for loading fuel data and managing truck stops.
"""
import csv
import os
from typing import List, Dict, Any
from django.conf import settings


def parse_csv_row(row: Dict[str, str]) -> Dict[str, Any]:
    """
    Parse a CSV row into a truck stop data dictionary.
    
    Args:
        row: Dictionary from csv.DictReader
    
    Returns:
        Parsed data dictionary with correct types
    """
    return {
        'opis_id': int(row['OPIS Truckstop ID']),
        'name': row['Truckstop Name'].strip(),
        'address': row['Address'].strip(),
        'city': row['City'].strip(),
        'state': row['State'].strip(),
        'rack_id': int(row['Rack ID']),
        'retail_price': float(row['Retail Price'])
    }


def load_csv_data(csv_path: str = None) -> List[Dict[str, Any]]:
    """
    Load truck stop data from CSV file.
    
    Args:
        csv_path: Optional path to CSV file
    
    Returns:
        List of truck stop data dictionaries
    """
    if csv_path is None:
        csv_path = os.path.join(
            settings.BASE_DIR.parent,
            'fuel-prices-for-be-assessment.csv'
        )
    
    data = []
    
    with open(csv_path, 'r', encoding='utf-8') as file:
        reader = csv.DictReader(file)
        for row in reader:
            try:
                data.append(parse_csv_row(row))
            except (ValueError, KeyError) as e:
                print(f"Warning: Skipped row due to error: {e}")
    
    return data


def get_states_from_csv(csv_path: str = None) -> List[str]:
    """
    Get unique state codes from CSV file.
    
    Args:
        csv_path: Optional path to CSV file
    
    Returns:
        Sorted list of unique state codes
    """
    data = load_csv_data(csv_path)
    states = set(row['state'] for row in data)
    return sorted(states)


def get_stops_by_state(csv_path: str = None) -> Dict[str, int]:
    """
    Get count of truck stops per state.
    
    Args:
        csv_path: Optional path to CSV file
    
    Returns:
        Dictionary mapping state codes to counts
    """
    data = load_csv_data(csv_path)
    counts = {}
    
    for row in data:
        state = row['state']
        counts[state] = counts.get(state, 0) + 1
    
    return dict(sorted(counts.items(), key=lambda x: -x[1]))

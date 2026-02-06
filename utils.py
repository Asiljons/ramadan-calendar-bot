"""
Utility functions for the Ramadan Calendar Bot.
Helper functions for viewing and managing data.
"""
import json
from storage import Storage
from datetime import datetime


def view_data(data_file: str = "ramadan_data.json"):
    """View all stored timetable data."""
    storage = Storage(data_file)
    cities = storage.get_cities()
    
    if not cities:
        print("No timetable data found.")
        return
    
    print(f"Available cities: {', '.join(cities)}\n")
    
    for city in cities:
        timetable = storage.get_timetable(city)
        print(f"\n{'='*50}")
        print(f"City: {city}")
        print(f"Entries: {len(timetable)}")
        print(f"{'='*50}")
        
        # Show first 10 entries
        for entry in timetable[:10]:
            print(f"  {entry.get('date')}: {entry.get('saharlik')} - {entry.get('iftorlik')}")
        
        if len(timetable) > 10:
            print(f"  ... and {len(timetable) - 10} more entries")


def check_today(data_file: str = "ramadan_data.json", city: str = None):
    """Check today's times for a city."""
    storage = Storage(data_file)
    
    if city:
        today_data = storage.get_today_times(city)
        if today_data:
            print(f"Today's times for {city}:")
            print(f"  Saharlik: {today_data.get('saharlik')}")
            print(f"  Iftorlik: {today_data.get('iftorlik')}")
        else:
            print(f"No data found for today in {city}")
    else:
        cities = storage.get_cities()
        if not cities:
            print("No cities available.")
            return
        
        print("Today's times for all cities:")
        for city in cities:
            today_data = storage.get_today_times(city)
            if today_data:
                print(f"\n{city}:")
                print(f"  Saharlik: {today_data.get('saharlik')}")
                print(f"  Iftorlik: {today_data.get('iftorlik')}")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        if sys.argv[1] == "view":
            view_data()
        elif sys.argv[1] == "today":
            city = sys.argv[2] if len(sys.argv) > 2 else None
            check_today(city=city)
        else:
            print("Usage:")
            print("  python utils.py view          - View all data")
            print("  python utils.py today [city]  - Check today's times")
    else:
        view_data()

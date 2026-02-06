"""
Parser module for extracting structured data from OCR text.
Handles parsing of dates, times, and city names from timetable images.
"""
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dateutil import parser as date_parser


class TimetableParser:
    """Parses OCR text to extract Ramadan timetable data."""
    
    def __init__(self):
        """Initialize parser with regex patterns."""
        # Time pattern: HH:MM or H:MM (24-hour format)
        self.time_pattern = re.compile(r'(\d{1,2}):(\d{2})')
        
        # Date patterns (various formats)
        self.date_patterns = [
            re.compile(r'(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})'),  # DD/MM/YYYY or DD-MM-YYYY
            re.compile(r'(\d{2,4})[./-](\d{1,2})[./-](\d{1,2})'),  # YYYY/MM/DD
        ]
        
        # Common Uzbek/Russian month names (for reference, if needed)
        self.month_names = {
            'yanvar': 1, 'fevral': 2, 'mart': 3, 'aprel': 4,
            'may': 5, 'iyun': 6, 'iyul': 7, 'avgust': 8,
            'sentyabr': 9, 'oktyabr': 10, 'noyabr': 11, 'dekabr': 12,
            'январь': 1, 'февраль': 2, 'март': 3, 'апрель': 4,
            'май': 5, 'июнь': 6, 'июль': 7, 'август': 8,
            'сентябрь': 9, 'октябрь': 10, 'ноябрь': 11, 'декабрь': 12
        }
    
    def extract_times(self, text: str) -> List[Tuple[str, str]]:
        """
        Extract all time pairs (saharlik, iftorlik) from text.
        
        Returns:
            List of tuples: (saharlik_time, iftorlik_time)
        """
        times = self.time_pattern.findall(text)
        
        # Convert to HH:MM format
        formatted_times = []
        for hour, minute in times:
            formatted_times.append(f"{int(hour):02d}:{int(minute):02d}")
        
        # Pair times (assuming saharlik comes before iftorlik in each row)
        pairs = []
        for i in range(0, len(formatted_times) - 1, 2):
            if i + 1 < len(formatted_times):
                pairs.append((formatted_times[i], formatted_times[i + 1]))
        
        return pairs
    
    def extract_dates(self, text: str) -> List[str]:
        """
        Extract dates from text.
        
        Returns:
            List of date strings in YYYY-MM-DD format
        """
        dates = []
        current_year = datetime.now().year
        
        for pattern in self.date_patterns:
            matches = pattern.findall(text)
            for match in matches:
                try:
                    if len(match) == 3:
                        # Try to determine format
                        parts = [int(x) for x in match]
                        
                        # Heuristic: if first part > 31, it's likely YYYY-MM-DD
                        if parts[0] > 31:
                            year, month, day = parts
                        # If third part > 31, it's likely DD-MM-YYYY
                        elif parts[2] > 31:
                            day, month, year = parts
                            if year < 100:
                                year += 2000
                        # Otherwise, assume DD-MM-YYYY
                        else:
                            day, month, year = parts
                            if year < 100:
                                year += 2000
                        
                        # Validate date
                        if 1 <= month <= 12 and 1 <= day <= 31:
                            date_str = f"{year}-{month:02d}-{day:02d}"
                            dates.append(date_str)
                except (ValueError, IndexError):
                    continue
        
        # Remove duplicates while preserving order
        seen = set()
        unique_dates = []
        for date in dates:
            if date not in seen:
                seen.add(date)
                unique_dates.append(date)
        
        return unique_dates
    
    def extract_city_name(self, text: str) -> Optional[str]:
        """
        Extract city name from text.
        Looks for common patterns or keywords.
        
        Returns:
            City name or None
        """
        # Common city names in Uzbekistan (add more as needed)
        cities = [
            'toshkent', 'samarqand', 'bukhara', 'andijan', 'namangan',
            'fergana', 'qarshi', 'nukus', 'guliston', 'jizzakh',
            'navoiy', 'urgench', 'termez', 'angren', 'bekobod',
            'tashkent', 'samarkand', 'bukhara', 'andijan', 'namangan',
            'фергана', 'ташкент', 'самарканд', 'бухара'
        ]
        
        text_lower = text.lower()
        
        for city in cities:
            if city in text_lower:
                # Capitalize first letter
                return city.capitalize()
        
        # If no city found, try to extract from first line or header
        lines = text.split('\n')[:5]  # Check first 5 lines
        for line in lines:
            line_clean = line.strip()
            if len(line_clean) > 2 and len(line_clean) < 30:
                # Might be a city name
                return line_clean
        
        return None
    
    def parse_table_structure(self, text: str) -> List[Dict]:
        """
        Parse OCR text to extract structured timetable data.
        
        Returns:
            List of dicts with keys: date, saharlik, iftorlik
        """
        # Split text into lines
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        
        # Extract dates and times
        dates = self.extract_dates(text)
        time_pairs = self.extract_times(text)
        
        # Try to match dates with times
        timetable = []
        
        # If we have equal numbers, pair them directly
        if len(dates) == len(time_pairs):
            for date, (saharlik, iftorlik) in zip(dates, time_pairs):
                timetable.append({
                    'date': date,
                    'saharlik': saharlik,
                    'iftorlik': iftorlik
                })
        # Otherwise, try to extract from line-by-line structure
        else:
            # Look for lines that contain both date and times
            for line in lines:
                line_dates = self.extract_dates(line)
                line_times = self.time_pattern.findall(line)
                
                if line_dates and len(line_times) >= 2:
                    date = line_dates[0]
                    # Take first two times as saharlik and iftorlik
                    saharlik = f"{int(line_times[0][0]):02d}:{int(line_times[0][1]):02d}"
                    iftorlik = f"{int(line_times[1][0]):02d}:{int(line_times[1][1]):02d}"
                    
                    timetable.append({
                        'date': date,
                        'saharlik': saharlik,
                        'iftorlik': iftorlik
                    })
        
        # Sort by date
        timetable.sort(key=lambda x: x['date'])
        
        return timetable
    
    def parse(self, ocr_text: str) -> Dict:
        """
        Main parsing function.
        
        Returns:
            Dict with keys: city, timetable (list of dicts)
        """
        city = self.extract_city_name(ocr_text)
        timetable = self.parse_table_structure(ocr_text)
        
        return {
            'city': city or 'Unknown',
            'timetable': timetable
        }

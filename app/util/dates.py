"""Date/time parsing and validation utilities."""

from datetime import datetime
from typing import Optional
import re


def parse_iso_datetime(date_str: str) -> Optional[datetime]:
    """
    Parse ISO 8601 datetime string to datetime object.
    
    Args:
        date_str: ISO 8601 formatted datetime string
        
    Returns:
        Parsed datetime object or None if parsing fails
    """
    if not date_str:
        return None
        
    try:
        # Handle various ISO formats
        # Remove Z suffix and replace with +00:00 for proper parsing
        normalized = date_str.replace("Z", "+00:00")
        
        # Try parsing with timezone info
        return datetime.fromisoformat(normalized)
    except ValueError:
        try:
            # Try without timezone info
            return datetime.fromisoformat(date_str.replace("Z", ""))
        except ValueError:
            return None


def is_valid_iso_datetime(date_str: str) -> bool:
    """
    Check if string is a valid ISO 8601 datetime.
    
    Args:
        date_str: String to validate
        
    Returns:
        True if valid ISO datetime, False otherwise
    """
    if not date_str:
        return False
        
    # Basic regex check for ISO format
    iso_pattern = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$"
    if not re.match(iso_pattern, date_str):
        return False
        
    # Try actual parsing
    return parse_iso_datetime(date_str) is not None


def to_fhir_datetime(date_str: str) -> str:
    """
    Convert datetime string to FHIR-compliant format.
    
    Args:
        date_str: Input datetime string
        
    Returns:
        FHIR-compliant datetime string
        
    Raises:
        ValueError: If datetime cannot be parsed
    """
    dt = parse_iso_datetime(date_str)
    if dt is None:
        raise ValueError(f"Invalid datetime format: {date_str}")
        
    # Return in ISO format with timezone
    return dt.isoformat()
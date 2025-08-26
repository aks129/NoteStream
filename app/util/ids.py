"""Utilities for generating deterministic IDs from data fields."""

import hashlib
from typing import List, Union


def hash_join(values: List[Union[str, int, float]], prefix: str = "") -> str:
    """
    Generate a deterministic hash-based ID from multiple values.
    
    Args:
        values: List of values to hash together
        prefix: Optional prefix for the ID
        
    Returns:
        Deterministic hash-based ID string
    """
    # Convert all values to strings and join with separator
    value_str = "|".join(str(v) for v in values if v is not None)
    
    # Create SHA-256 hash
    hash_obj = hashlib.sha256(value_str.encode("utf-8"))
    hash_hex = hash_obj.hexdigest()
    
    # Take first 16 characters for reasonable ID length
    short_hash = hash_hex[:16]
    
    if prefix:
        return f"{prefix}-{short_hash}"
    return short_hash


def generate_observation_id(patient_id: str, loinc_code: str, datetime_str: str) -> str:
    """
    Generate deterministic Observation ID from key identifying fields.
    
    Args:
        patient_id: Patient identifier
        loinc_code: LOINC code for the observation
        datetime_str: ISO datetime string
        
    Returns:
        Deterministic observation ID
    """
    return hash_join([patient_id, loinc_code, datetime_str], prefix="obs")
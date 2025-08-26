"""FHIR Observation builder using fhir.resources library."""

from typing import Dict, Any, Union
from decimal import Decimal
from fhir.resources.observation import Observation
from fhir.resources.bundle import Bundle, BundleEntry, BundleEntryRequest
import orjson


def _convert_decimals_to_floats(data: Any) -> Any:
    """
    Recursively convert Decimal objects to floats for JSON serialization.
    
    Args:
        data: Data structure that may contain Decimals
        
    Returns:
        Data structure with Decimals converted to floats
    """
    if isinstance(data, Decimal):
        return float(data)
    elif isinstance(data, dict):
        return {key: _convert_decimals_to_floats(value) for key, value in data.items()}
    elif isinstance(data, list):
        return [_convert_decimals_to_floats(item) for item in data]
    else:
        return data


class ObservationBuilder:
    """Builder for FHIR Observation resources."""
    
    @staticmethod
    def build_observation(data: Dict[str, Any]) -> Observation:
        """
        Build a FHIR Observation from dictionary data.
        
        Args:
            data: Dictionary containing observation data
            
        Returns:
            Validated FHIR Observation resource
            
        Raises:
            ValueError: If data is invalid for FHIR Observation
        """
        try:
            return Observation(**data)
        except Exception as e:
            raise ValueError(f"Invalid FHIR Observation data: {e}")
    
    @staticmethod
    def build_transaction_bundle(observations: list[Observation]) -> Bundle:
        """
        Build a FHIR transaction Bundle from Observation resources.
        
        Args:
            observations: List of FHIR Observation resources
            
        Returns:
            FHIR Bundle with transaction type
        """
        entries = []
        
        for obs in observations:
            entry = BundleEntry(
                resource=obs,
                request=BundleEntryRequest(
                    method="PUT",
                    url=f"Observation/{obs.id}"
                )
            )
            entries.append(entry)
        
        return Bundle(
            type="transaction",
            entry=entries
        )
    
    @staticmethod
    def to_json(resource: Any) -> str:
        """
        Serialize FHIR resource to JSON string using orjson.
        
        Args:
            resource: FHIR resource object
            
        Returns:
            JSON string representation
        """
        # Use dict() to get dictionary, then orjson for fast serialization
        data = resource.dict(exclude_none=True)
        # Convert any Decimal values to float for JSON serialization
        data = _convert_decimals_to_floats(data)
        return orjson.dumps(data, option=orjson.OPT_INDENT_2).decode('utf-8')
    
    @staticmethod
    def to_ndjson_line(resource: Any) -> str:
        """
        Serialize FHIR resource to NDJSON line (compact JSON).
        
        Args:
            resource: FHIR resource object
            
        Returns:
            Compact JSON string (single line)
        """
        data = resource.dict(exclude_none=True)
        # Convert any Decimal values to float for JSON serialization
        data = _convert_decimals_to_floats(data)
        return orjson.dumps(data).decode('utf-8')
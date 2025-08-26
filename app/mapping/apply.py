"""Apply YAML mappings to transform data rows into FHIR resources."""

from typing import Dict, Any, List, Union
import re
from app.mapping.loader import MappingSpec, FieldMapping
from app.util.ids import hash_join
from app.util.dates import to_fhir_datetime


def set_nested_field(data: Dict[str, Any], path: str, value: Any) -> None:
    """
    Set a nested field value using dot notation and array indices.
    
    Args:
        data: Dictionary to modify
        path: Dot-separated path like "code.coding[0].system"
        value: Value to set
    """
    parts = path.split(".")
    current = data
    
    # Navigate to the parent of the target field
    for part in parts[:-1]:
        # Handle array notation like "coding[0]"
        if "[" in part and part.endswith("]"):
            field_name = part.split("[")[0]
            index = int(part.split("[")[1].rstrip("]"))
            
            # Ensure the field exists and is a list
            if field_name not in current:
                current[field_name] = []
            
            # Extend list if necessary
            while len(current[field_name]) <= index:
                current[field_name].append({})
            
            current = current[field_name][index]
        else:
            # Regular nested field
            if part not in current:
                current[part] = {}
            current = current[part]
    
    # Set the final field
    final_key = parts[-1]
    if "[" in final_key and final_key.endswith("]"):
        field_name = final_key.split("[")[0]
        index = int(final_key.split("[")[1].rstrip("]"))
        
        if field_name not in current:
            current[field_name] = []
        
        while len(current[field_name]) <= index:
            current[field_name].append(None)
        
        current[field_name][index] = value
    else:
        current[final_key] = value


def apply_field_mapping(
    row_data: Dict[str, Any], 
    field_path: str, 
    mapping: FieldMapping
) -> Any:
    """
    Apply a single field mapping to transform data.
    
    Args:
        row_data: Source data row
        field_path: Target FHIR field path
        mapping: Mapping configuration
        
    Returns:
        Transformed value
        
    Raises:
        ValueError: If mapping cannot be applied
    """
    # Handle const values
    if mapping.const is not None:
        return mapping.const
    
    # Handle template interpolation
    if mapping.template is not None:
        template = mapping.template
        for key, value in row_data.items():
            template = template.replace(f"{{{key}}}", str(value))
        return template
    
    # Handle field mapping
    if mapping.from_field is not None:
        if isinstance(mapping.from_field, list):
            # Multi-field mapping for transforms
            values = [row_data.get(field) for field in mapping.from_field]
            
            if mapping.transform == "hash_join":
                return hash_join(values)
            else:
                raise ValueError(f"Unknown transform: {mapping.transform}")
        else:
            # Single field mapping
            value = row_data.get(mapping.from_field)
            
            if value is None:
                return None
            
            # Apply casting if specified
            if mapping.cast:
                if mapping.cast == "float":
                    try:
                        return float(value)
                    except (ValueError, TypeError):
                        raise ValueError(f"Cannot cast '{value}' to float for field {field_path}")
                elif mapping.cast == "int":
                    try:
                        return int(value)
                    except (ValueError, TypeError):
                        raise ValueError(f"Cannot cast '{value}' to int for field {field_path}")
                elif mapping.cast == "str":
                    return str(value)
                else:
                    raise ValueError(f"Unknown cast type: {mapping.cast}")
            
            return value
    
    raise ValueError(f"No valid mapping source for field {field_path}")


def map_row_to_observation(row_data: Dict[str, Any], spec: MappingSpec) -> Dict[str, Any]:
    """
    Transform a data row into a FHIR Observation resource.
    
    Args:
        row_data: Source data row
        spec: Mapping specification
        
    Returns:
        FHIR Observation resource as dictionary
        
    Raises:
        ValueError: If mapping fails
    """
    observation = {
        "resourceType": spec.resource_type
    }
    
    # Apply all field mappings
    for field_path, mapping in spec.field_mappings.items():
        try:
            value = apply_field_mapping(row_data, field_path, mapping)
            
            if value is not None:
                # Special handling for datetime fields
                if field_path == "effectiveDateTime" and isinstance(value, str):
                    value = to_fhir_datetime(value)
                
                set_nested_field(observation, field_path, value)
        
        except Exception as e:
            raise ValueError(f"Failed to map field '{field_path}': {e}")
    
    return observation


def validate_observation_structure(obs: Dict[str, Any]) -> List[str]:
    """
    Validate basic FHIR Observation structure.
    
    Args:
        obs: Observation resource dictionary
        
    Returns:
        List of validation error messages
    """
    errors = []
    
    # Check required fields
    if obs.get("resourceType") != "Observation":
        errors.append("resourceType must be 'Observation'")
    
    if not obs.get("id"):
        errors.append("Missing required field: id")
    
    if not obs.get("status"):
        errors.append("Missing required field: status")
    
    if not obs.get("code"):
        errors.append("Missing required field: code")
    
    # Validate status value
    valid_statuses = ["final", "amended", "corrected", "preliminary", "cancelled", "entered-in-error"]
    if obs.get("status") not in valid_statuses:
        errors.append(f"Invalid status: {obs.get('status')}")
    
    return errors
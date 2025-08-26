"""YAML mapping specification loader and validator."""

from typing import Dict, Any, List, Optional, Union
from pathlib import Path
import yaml
from pydantic import BaseModel, validator


class FieldMapping(BaseModel):
    """Configuration for mapping a single field."""
    
    from_field: Optional[Union[str, List[str]]] = None
    const: Optional[Any] = None
    template: Optional[str] = None
    cast: Optional[str] = None
    transform: Optional[str] = None
    
    class Config:
        # Allow 'from' as field name by using alias
        fields = {"from_field": "from"}
    
    @validator("from_field", pre=True)
    def validate_from_field(cls, v):
        """Allow 'from' key to be mapped to 'from_field'."""
        return v
    
    def __init__(self, **data):
        # Handle the 'from' key specially
        if "from" in data and "from_field" not in data:
            data["from_field"] = data.pop("from")
        super().__init__(**data)


class MappingSpec(BaseModel):
    """Complete YAML mapping specification."""
    
    resource_type: str
    field_mappings: Dict[str, FieldMapping]
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MappingSpec":
        """Create MappingSpec from dictionary loaded from YAML."""
        resource_type = data.pop("resourceType", "Observation")
        
        # Convert remaining items to FieldMapping objects
        field_mappings = {}
        for key, value in data.items():
            if isinstance(value, dict):
                field_mappings[key] = FieldMapping(**value)
            else:
                # Handle simple value mappings
                field_mappings[key] = FieldMapping(const=value)
        
        return cls(resource_type=resource_type, field_mappings=field_mappings)


def load_mapping_spec(yaml_path: Union[str, Path]) -> MappingSpec:
    """
    Load and validate YAML mapping specification.
    
    Args:
        yaml_path: Path to YAML mapping file
        
    Returns:
        Validated MappingSpec object
        
    Raises:
        FileNotFoundError: If YAML file doesn't exist
        yaml.YAMLError: If YAML is invalid
        ValueError: If mapping spec is invalid
    """
    yaml_path = Path(yaml_path)
    
    if not yaml_path.exists():
        raise FileNotFoundError(f"Mapping YAML not found: {yaml_path}")
    
    try:
        with open(yaml_path, "r") as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise yaml.YAMLError(f"Invalid YAML in {yaml_path}: {e}")
    
    if not isinstance(data, dict):
        raise ValueError(f"YAML must contain a mapping object: {yaml_path}")
    
    try:
        return MappingSpec.from_dict(data)
    except Exception as e:
        raise ValueError(f"Invalid mapping specification: {e}")


def validate_mapping_spec(spec: MappingSpec) -> List[str]:
    """
    Validate mapping specification for common issues.
    
    Args:
        spec: MappingSpec to validate
        
    Returns:
        List of validation warnings/errors
    """
    issues = []
    
    # Check for required FHIR fields
    required_fields = ["id", "status", "code"]
    for field in required_fields:
        if field not in spec.field_mappings:
            issues.append(f"Missing required field mapping: {field}")
    
    # Check for conflicting field specifications
    for field_path, mapping in spec.field_mappings.items():
        sources = sum([
            1 if mapping.from_field is not None else 0,
            1 if mapping.const is not None else 0,
            1 if mapping.template is not None else 0
        ])
        
        if sources == 0:
            issues.append(f"Field '{field_path}' has no source specified")
        elif sources > 1:
            issues.append(f"Field '{field_path}' has multiple sources specified")
    
    return issues
"""Tests for FHIR mapping functionality."""

import pytest
from app.mapping.loader import load_mapping_spec, MappingSpec
from app.mapping.apply import map_row_to_observation, apply_field_mapping
from app.validate.fhir_checks import validate_fhir_observation
import tempfile
import yaml


@pytest.fixture
def sample_mapping_spec():
    """Create a sample mapping specification for testing."""
    mapping_data = {
        "resourceType": "Observation",
        "id": {
            "from": ["patient_id", "loinc", "obs_datetime"],
            "transform": "hash_join"
        },
        "status": {
            "from": "status"
        },
        "code.coding[0].system": {
            "const": "http://loinc.org"
        },
        "code.coding[0].code": {
            "from": "loinc"
        },
        "subject.reference": {
            "template": "Patient/{patient_id}"
        },
        "effectiveDateTime": {
            "from": "obs_datetime"
        },
        "valueQuantity.value": {
            "from": "value",
            "cast": "float"
        },
        "valueQuantity.unit": {
            "from": "unit"
        }
    }
    
    return MappingSpec.from_dict(mapping_data)


@pytest.fixture
def sample_row_data():
    """Create sample CSV row data."""
    return {
        "patient_id": "12345",
        "encounter_id": "enc-001",
        "obs_datetime": "2025-07-01T09:12:00Z",
        "loinc": "718-7",
        "system": "http://loinc.org",
        "value": "13.4",
        "unit": "g/dL",
        "status": "final"
    }


def test_mapping_spec_loading():
    """Test loading mapping specification from YAML."""
    yaml_content = """
    resourceType: Observation
    id:
      from: ["patient_id", "loinc"]
      transform: hash_join
    status:
      from: status
    code.coding[0].code:
      from: loinc
    """
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write(yaml_content)
        yaml_path = f.name
    
    try:
        spec = load_mapping_spec(yaml_path)
        assert spec.resource_type == "Observation"
        assert len(spec.field_mappings) == 3
        assert "id" in spec.field_mappings
        assert spec.field_mappings["id"].transform == "hash_join"
    finally:
        import os
        os.unlink(yaml_path)


def test_simple_field_mapping(sample_row_data):
    """Test simple field mapping."""
    from app.mapping.loader import FieldMapping
    
    # Test const mapping
    const_mapping = FieldMapping(const="http://loinc.org")
    result = apply_field_mapping(sample_row_data, "test", const_mapping)
    assert result == "http://loinc.org"
    
    # Test from mapping
    from_mapping = FieldMapping(from_field="status")
    result = apply_field_mapping(sample_row_data, "test", from_mapping)
    assert result == "final"
    
    # Test template mapping
    template_mapping = FieldMapping(template="Patient/{patient_id}")
    result = apply_field_mapping(sample_row_data, "test", template_mapping)
    assert result == "Patient/12345"


def test_cast_field_mapping(sample_row_data):
    """Test field mapping with casting."""
    from app.mapping.loader import FieldMapping
    
    # Test float casting
    float_mapping = FieldMapping(from_field="value", cast="float")
    result = apply_field_mapping(sample_row_data, "test", float_mapping)
    assert result == 13.4
    assert isinstance(result, float)


def test_hash_join_mapping(sample_row_data):
    """Test hash_join transform mapping."""
    from app.mapping.loader import FieldMapping
    
    hash_mapping = FieldMapping(from_field=["patient_id", "loinc"], transform="hash_join")
    result = apply_field_mapping(sample_row_data, "test", hash_mapping)
    
    assert isinstance(result, str)
    assert len(result) == 16  # Default hash length
    
    # Same inputs should produce same hash
    result2 = apply_field_mapping(sample_row_data, "test", hash_mapping)
    assert result == result2


def test_row_to_observation_mapping(sample_row_data, sample_mapping_spec):
    """Test complete row to observation mapping."""
    observation_dict = map_row_to_observation(sample_row_data, sample_mapping_spec)
    
    # Verify basic structure
    assert observation_dict["resourceType"] == "Observation"
    assert "id" in observation_dict
    assert observation_dict["status"] == "final"
    
    # Verify nested structures
    assert "code" in observation_dict
    assert "coding" in observation_dict["code"]
    assert len(observation_dict["code"]["coding"]) == 1
    assert observation_dict["code"]["coding"][0]["system"] == "http://loinc.org"
    assert observation_dict["code"]["coding"][0]["code"] == "718-7"
    
    # Verify subject reference
    assert observation_dict["subject"]["reference"] == "Patient/12345"
    
    # Verify value quantity
    assert "valueQuantity" in observation_dict
    assert observation_dict["valueQuantity"]["value"] == 13.4
    assert observation_dict["valueQuantity"]["unit"] == "g/dL"


def test_fhir_validation_success(sample_row_data, sample_mapping_spec):
    """Test successful FHIR validation."""
    observation_dict = map_row_to_observation(sample_row_data, sample_mapping_spec)
    validation_result = validate_fhir_observation(observation_dict)
    
    assert validation_result["valid"] == True
    assert validation_result["observation"] is not None
    assert len(validation_result["errors"]) == 0


def test_fhir_validation_failure():
    """Test FHIR validation with invalid data."""
    invalid_obs = {
        "resourceType": "Observation",
        # Missing required fields like id, status, code
    }
    
    validation_result = validate_fhir_observation(invalid_obs)
    assert validation_result["valid"] == False
    assert len(validation_result["errors"]) > 0
    assert validation_result["observation"] is None


def test_missing_field_mapping(sample_row_data):
    """Test mapping with missing required field."""
    from app.mapping.loader import FieldMapping
    
    # Try to map a field that doesn't exist in the row
    missing_mapping = FieldMapping(from_field="nonexistent_field")
    result = apply_field_mapping(sample_row_data, "test", missing_mapping)
    
    assert result is None


def test_invalid_cast_mapping(sample_row_data):
    """Test mapping with invalid cast."""
    from app.mapping.loader import FieldMapping
    
    # Try to cast non-numeric string to float
    sample_row_data["value"] = "not_a_number"
    cast_mapping = FieldMapping(from_field="value", cast="float")
    
    with pytest.raises(ValueError):
        apply_field_mapping(sample_row_data, "test", cast_mapping)
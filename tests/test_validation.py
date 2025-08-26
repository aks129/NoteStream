"""Tests for data validation functionality."""

import pytest
import polars as pl
from datetime import datetime
from app.validate.dataframe_checks import validate_dataframe, create_observation_schema
from app.validate.fhir_checks import validate_fhir_observation, perform_logical_checks
from fhir.resources.observation import Observation


def test_valid_dataframe():
    """Test validation of a valid DataFrame."""
    data = {
        "patient_id": ["12345", "67890"],
        "encounter_id": ["enc-001", "enc-002"],
        "obs_datetime": ["2025-07-01T09:12:00Z", "2025-07-02T10:15:00Z"],
        "loinc": ["718-7", "789-8"],
        "system": ["http://loinc.org", "http://loinc.org"],
        "value": ["13.4", "5.2"],
        "unit": ["g/dL", "10*3/uL"],
        "status": ["final", "final"]
    }
    
    df = pl.DataFrame(data)
    result = validate_dataframe(df)
    
    assert result["valid"] == True
    assert result["validated_df"] is not None
    assert len(result["errors"]) == 0


def test_invalid_status_dataframe():
    """Test validation with invalid status values."""
    data = {
        "patient_id": ["12345"],
        "encounter_id": ["enc-001"],
        "obs_datetime": ["2025-07-01T09:12:00Z"],
        "loinc": ["718-7"],
        "system": ["http://loinc.org"],
        "value": ["13.4"],
        "unit": ["g/dL"],
        "status": ["invalid_status"]  # Invalid status
    }
    
    df = pl.DataFrame(data)
    result = validate_dataframe(df)
    
    assert result["valid"] == False
    assert len(result["errors"]) > 0
    assert any("status" in error.lower() for error in result["errors"])


def test_missing_required_fields_dataframe():
    """Test validation with missing required fields."""
    data = {
        "patient_id": ["12345"],
        "encounter_id": ["enc-001"],
        # Missing obs_datetime, loinc, etc.
        "value": ["13.4"],
        "unit": ["g/dL"],
        "status": ["final"]
    }
    
    df = pl.DataFrame(data)
    
    # This should fail because required columns are missing
    with pytest.raises(Exception):  # Polars will raise an exception for missing columns
        result = validate_dataframe(df)


def test_invalid_datetime_format():
    """Test validation with invalid datetime format."""
    data = {
        "patient_id": ["12345"],
        "encounter_id": ["enc-001"],
        "obs_datetime": ["not-a-datetime"],  # Invalid datetime
        "loinc": ["718-7"],
        "system": ["http://loinc.org"],
        "value": ["13.4"],
        "unit": ["g/dL"],
        "status": ["final"]
    }
    
    df = pl.DataFrame(data)
    result = validate_dataframe(df)
    
    assert result["valid"] == False
    assert len(result["errors"]) > 0


def test_valid_fhir_observation():
    """Test validation of a valid FHIR Observation."""
    obs_data = {
        "resourceType": "Observation",
        "id": "obs-123",
        "status": "final",
        "code": {
            "coding": [{
                "system": "http://loinc.org",
                "code": "718-7"
            }]
        },
        "subject": {
            "reference": "Patient/12345"
        },
        "effectiveDateTime": "2025-07-01T09:12:00Z",
        "valueQuantity": {
            "value": 13.4,
            "unit": "g/dL",
            "system": "http://unitsofmeasure.org"
        }
    }
    
    result = validate_fhir_observation(obs_data)
    
    assert result["valid"] == True
    assert result["observation"] is not None
    assert len(result["errors"]) == 0


def test_invalid_fhir_observation():
    """Test validation of invalid FHIR Observation."""
    obs_data = {
        "resourceType": "Observation",
        # Missing required fields: id, status, code
        "subject": {
            "reference": "Patient/12345"
        }
    }
    
    result = validate_fhir_observation(obs_data)
    
    assert result["valid"] == False
    assert result["observation"] is None
    assert len(result["errors"]) > 0


def test_logical_checks_numeric_value():
    """Test logical checks for numeric values."""
    # Create a valid observation with non-numeric value
    obs_data = {
        "resourceType": "Observation",
        "id": "obs-123",
        "status": "final",
        "code": {
            "coding": [{
                "system": "http://loinc.org",
                "code": "718-7"
            }]
        },
        "subject": {
            "reference": "Patient/12345"
        },
        "valueQuantity": {
            "value": "not_a_number",  # Non-numeric value
            "unit": "g/dL"
        }
    }
    
    observation = Observation(**obs_data)
    warnings = perform_logical_checks(observation)
    
    assert len(warnings) > 0
    assert any("numeric" in warning.lower() for warning in warnings)


def test_logical_checks_future_date():
    """Test logical checks for future dates."""
    future_date = datetime.now().replace(year=datetime.now().year + 1).isoformat() + "Z"
    
    obs_data = {
        "resourceType": "Observation", 
        "id": "obs-123",
        "status": "final",
        "code": {
            "coding": [{
                "system": "http://loinc.org",
                "code": "718-7"
            }]
        },
        "subject": {
            "reference": "Patient/12345"
        },
        "effectiveDateTime": future_date,  # Future date
        "valueQuantity": {
            "value": 13.4,
            "unit": "g/dL"
        }
    }
    
    observation = Observation(**obs_data)
    warnings = perform_logical_checks(observation)
    
    assert len(warnings) > 0
    assert any("future" in warning.lower() for warning in warnings)


def test_schema_creation():
    """Test that observation schema can be created."""
    schema_class = create_observation_schema()
    
    # Verify the schema has expected fields
    schema_instance = schema_class()
    
    # This is a basic test to ensure schema creation doesn't fail
    assert schema_class is not None
    assert hasattr(schema_class, '__annotations__')


def test_null_values_validation():
    """Test validation behavior with null values."""
    data = {
        "patient_id": ["12345", None],  # Null patient_id should fail
        "encounter_id": ["enc-001", "enc-002"],
        "obs_datetime": ["2025-07-01T09:12:00Z", "2025-07-02T10:15:00Z"],
        "loinc": ["718-7", "789-8"],
        "system": ["http://loinc.org", "http://loinc.org"],
        "value": ["13.4", "5.2"],
        "unit": ["g/dL", "10*3/uL"],
        "status": ["final", "final"]
    }
    
    df = pl.DataFrame(data)
    result = validate_dataframe(df)
    
    assert result["valid"] == False
    assert len(result["errors"]) > 0
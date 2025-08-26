"""FHIR resource validation using pydantic and fhir.resources."""

from typing import Dict, Any, List, Tuple
from fhir.resources.observation import Observation
from pydantic import ValidationError
import logging

logger = logging.getLogger(__name__)


def validate_fhir_observation(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate data as FHIR Observation resource.
    
    Args:
        data: Dictionary representing FHIR Observation
        
    Returns:
        Dictionary with validation results
    """
    errors = []
    warnings = []
    
    try:
        # Attempt to create FHIR Observation
        observation = Observation(**data)
        
        # Additional logical checks
        logical_checks = perform_logical_checks(observation)
        warnings.extend(logical_checks)
        
        return {
            "valid": True,
            "errors": errors,
            "warnings": warnings,
            "observation": observation
        }
        
    except ValidationError as e:
        # Parse pydantic validation errors
        for error in e.errors():
            field_path = " -> ".join(str(loc) for loc in error["loc"])
            error_msg = error["msg"]
            error_type = error["type"]
            
            errors.append(f"Field '{field_path}': {error_msg} (type: {error_type})")
        
        return {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
            "observation": None
        }
    
    except Exception as e:
        errors.append(f"Unexpected validation error: {str(e)}")
        return {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
            "observation": None
        }


def perform_logical_checks(observation: Observation) -> List[str]:
    """
    Perform logical consistency checks on FHIR Observation.
    
    Args:
        observation: Validated FHIR Observation resource
        
    Returns:
        List of warning messages
    """
    warnings = []
    
    # Check if valueQuantity.value is numeric
    if hasattr(observation, 'valueQuantity') and observation.valueQuantity:
        value = observation.valueQuantity.value
        if value is not None:
            try:
                float(value)
            except (ValueError, TypeError):
                warnings.append(f"valueQuantity.value '{value}' is not numeric")
    
    # Check if effectiveDateTime is not in the future
    if hasattr(observation, 'effectiveDateTime') and observation.effectiveDateTime:
        from datetime import datetime
        try:
            obs_datetime = observation.effectiveDateTime
            if isinstance(obs_datetime, str):
                # Parse the datetime string
                from app.util.dates import parse_iso_datetime
                parsed_dt = parse_iso_datetime(obs_datetime)
                if parsed_dt and parsed_dt > datetime.now(parsed_dt.tzinfo):
                    warnings.append("effectiveDateTime is in the future")
        except Exception:
            warnings.append("Unable to validate effectiveDateTime")
    
    # Check for required US Core elements
    if not hasattr(observation, 'subject') or not observation.subject:
        warnings.append("Missing subject reference (recommended for US Core)")
    
    if hasattr(observation, 'code') and observation.code:
        if not observation.code.coding or len(observation.code.coding) == 0:
            warnings.append("Missing code.coding array")
        else:
            coding = observation.code.coding[0]
            if not coding.system or not coding.code:
                warnings.append("Missing code.coding.system or code.coding.code")
    
    return warnings


def batch_validate_observations(
    observation_data_list: List[Dict[str, Any]]
) -> Tuple[List[Observation], List[Dict[str, Any]]]:
    """
    Validate a batch of observation data dictionaries.
    
    Args:
        observation_data_list: List of dictionaries to validate
        
    Returns:
        Tuple of (valid_observations, validation_errors)
    """
    valid_observations = []
    all_errors = []
    
    for i, data in enumerate(observation_data_list):
        try:
            result = validate_fhir_observation(data)
            
            if result["valid"]:
                valid_observations.append(result["observation"])
            else:
                error_info = {
                    "row_index": i,
                    "patient_id": data.get("subject", {}).get("reference", "").replace("Patient/", ""),
                    "observation_id": data.get("id", "unknown"),
                    "errors": result["errors"],
                    "warnings": result["warnings"]
                }
                all_errors.append(error_info)
                
        except Exception as e:
            logger.exception(f"Unexpected error validating observation {i}")
            error_info = {
                "row_index": i,
                "patient_id": "unknown",
                "observation_id": data.get("id", "unknown"),
                "errors": [f"Validation failed: {str(e)}"],
                "warnings": []
            }
            all_errors.append(error_info)
    
    return valid_observations, all_errors


def generate_validation_report(
    total_rows: int,
    valid_observations: List[Observation],
    errors: List[Dict[str, Any]]
) -> str:
    """
    Generate a human-readable validation report.
    
    Args:
        total_rows: Total number of input rows
        valid_observations: List of successfully validated observations
        errors: List of validation error dictionaries
        
    Returns:
        Formatted validation report string
    """
    valid_count = len(valid_observations)
    error_count = len(errors)
    
    report = [
        "=== FHIR Validation Report ===",
        f"Total input rows: {total_rows}",
        f"Successfully validated: {valid_count}",
        f"Validation failures: {error_count}",
        f"Success rate: {(valid_count/total_rows)*100:.1f}%" if total_rows > 0 else "Success rate: 0%"
    ]
    
    if errors:
        report.append("\n=== Validation Errors ===")
        for error in errors[:10]:  # Show first 10 errors
            report.append(f"Row {error['row_index']} (Patient: {error['patient_id']}):")
            for err_msg in error['errors'][:3]:  # Show first 3 errors per row
                report.append(f"  - {err_msg}")
        
        if len(errors) > 10:
            report.append(f"... and {len(errors) - 10} more errors")
    
    return "\n".join(report)
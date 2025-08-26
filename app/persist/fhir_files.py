"""File persistence for FHIR resources - NDJSON and Bundle formats."""

import os
from pathlib import Path
from typing import List
from fhir.resources.observation import Observation
from fhir.resources.bundle import Bundle
from app.models.observation_builder import ObservationBuilder
import logging

logger = logging.getLogger(__name__)


def ensure_output_directory(output_dir: str) -> Path:
    """
    Ensure output directory exists.
    
    Args:
        output_dir: Output directory path
        
    Returns:
        Path object for the output directory
    """
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_observations_ndjson(
    observations: List[Observation], 
    output_dir: str,
    filename: str = "observations.ndjson"
) -> str:
    """
    Write FHIR Observations to NDJSON file (one JSON object per line).
    
    Args:
        observations: List of FHIR Observation resources
        output_dir: Output directory path
        filename: Output filename
        
    Returns:
        Path to the written file
        
    Raises:
        IOError: If file writing fails
    """
    output_path = ensure_output_directory(output_dir)
    file_path = output_path / filename
    
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            for obs in observations:
                ndjson_line = ObservationBuilder.to_ndjson_line(obs)
                f.write(ndjson_line + '\n')
        
        logger.info(f"Wrote {len(observations)} observations to {file_path}")
        return str(file_path)
        
    except Exception as e:
        logger.error(f"Failed to write NDJSON file {file_path}: {e}")
        raise IOError(f"Failed to write NDJSON file: {e}")


def write_transaction_bundle(
    observations: List[Observation],
    output_dir: str,
    filename: str = "bundle.json"
) -> str:
    """
    Write FHIR transaction Bundle to JSON file.
    
    Args:
        observations: List of FHIR Observation resources
        output_dir: Output directory path
        filename: Output filename
        
    Returns:
        Path to the written file
        
    Raises:
        IOError: If file writing fails
    """
    output_path = ensure_output_directory(output_dir)
    file_path = output_path / filename
    
    try:
        # Build transaction bundle
        bundle = ObservationBuilder.build_transaction_bundle(observations)
        
        # Write to file
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(ObservationBuilder.to_json(bundle))
        
        logger.info(f"Wrote transaction bundle with {len(observations)} observations to {file_path}")
        return str(file_path)
        
    except Exception as e:
        logger.error(f"Failed to write bundle file {file_path}: {e}")
        raise IOError(f"Failed to write bundle file: {e}")


def write_validation_log(
    validation_errors: List[dict],
    output_dir: str,
    filename: str = "validation_errors.json"
) -> str:
    """
    Write validation errors to JSON log file.
    
    Args:
        validation_errors: List of validation error dictionaries
        output_dir: Output directory path
        filename: Output filename
        
    Returns:
        Path to the written file
        
    Raises:
        IOError: If file writing fails
    """
    if not validation_errors:
        logger.info("No validation errors to write")
        return ""
    
    output_path = ensure_output_directory(output_dir)
    file_path = output_path / filename
    
    try:
        import orjson
        
        with open(file_path, 'wb') as f:
            f.write(orjson.dumps(validation_errors, option=orjson.OPT_INDENT_2))
        
        logger.info(f"Wrote {len(validation_errors)} validation errors to {file_path}")
        return str(file_path)
        
    except Exception as e:
        logger.error(f"Failed to write validation log {file_path}: {e}")
        raise IOError(f"Failed to write validation log: {e}")


def write_processing_summary(
    summary: dict,
    output_dir: str,
    filename: str = "processing_summary.json"
) -> str:
    """
    Write processing summary to JSON file.
    
    Args:
        summary: Processing summary dictionary
        output_dir: Output directory path
        filename: Output filename
        
    Returns:
        Path to the written file
    """
    output_path = ensure_output_directory(output_dir)
    file_path = output_path / filename
    
    try:
        import orjson
        
        with open(file_path, 'wb') as f:
            f.write(orjson.dumps(summary, option=orjson.OPT_INDENT_2))
        
        logger.info(f"Wrote processing summary to {file_path}")
        return str(file_path)
        
    except Exception as e:
        logger.error(f"Failed to write processing summary {file_path}: {e}")
        raise IOError(f"Failed to write processing summary: {e}")
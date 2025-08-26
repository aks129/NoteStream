"""DataFrame validation using Pandera with Polars backend."""

import polars as pl
from typing import List, Dict, Any
import pandera.polars as pa
from pandera.polars import Check
from app.util.dates import is_valid_iso_datetime


def create_observation_schema() -> pa.DataFrameModel:
    """
    Create Pandera schema for observation input data.
    
    Returns:
        Pandera DataFrameModel for validation
    """
    
    class ObservationSchema(pa.DataFrameModel):
        """Schema for clinical observation CSV data."""
        
        patient_id: str = pa.Field(nullable=False, description="Patient identifier")
        encounter_id: str = pa.Field(nullable=False, description="Encounter identifier")
        obs_datetime: str = pa.Field(
            nullable=False,
            description="Observation datetime in ISO 8601 format"
        )
        loinc: str = pa.Field(nullable=False, description="LOINC code")
        system: str = pa.Field(nullable=False, description="Code system URL")
        value: float = pa.Field(nullable=False, description="Observation value")
        unit: str = pa.Field(nullable=False, description="Unit of measure")
        status: str = pa.Field(
            nullable=False,
            description="Observation status"
        )
        
        class Config:
            strict = True  # No additional columns allowed
    
    return ObservationSchema


def validate_dataframe(df: pl.DataFrame) -> Dict[str, Any]:
    """
    Validate DataFrame against observation schema.
    
    Args:
        df: Polars DataFrame to validate
        
    Returns:
        Dictionary with validation results
    """
    schema = create_observation_schema()
    errors = []
    warnings = []
    
    try:
        # Convert numeric IDs to strings if needed (common issue with CSV imports)
        df_converted = df.with_columns([
            pl.col("patient_id").cast(pl.Utf8),
            pl.col("encounter_id").cast(pl.Utf8)
        ])
        
        # Attempt validation on converted DataFrame
        validated_df = schema.validate(df_converted)
        
        # Additional business rule checks
        numeric_value_check = check_numeric_values(df_converted)
        if numeric_value_check:
            warnings.extend(numeric_value_check)
        
        future_date_check = check_future_dates(df_converted)
        if future_date_check:
            warnings.extend(future_date_check)
            
        return {
            "valid": True,
            "errors": errors,
            "warnings": warnings,
            "validated_df": df_converted  # Return converted df
        }
        
    except pa.errors.SchemaError as e:
        # Parse Pandera errors
        try:
            if hasattr(e, 'failure_cases') and hasattr(e.failure_cases, 'to_dicts'):
                for error in e.failure_cases.to_dicts():
                    row_idx = error.get("index", "unknown")
                    column = error.get("column", "unknown")
                    check = error.get("check", "unknown")
                    errors.append(f"Row {row_idx}, Column '{column}': {check}")
            else:
                errors.append(f"Schema validation failed: {str(e)}")
        except Exception as parse_error:
            errors.append(f"Schema validation failed: {str(e)} (parse error: {str(parse_error)})")
        
        return {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
            "validated_df": df  # Return original df even with errors so we can inspect data
        }


def check_numeric_values(df: pl.DataFrame) -> List[str]:
    """
    Check if value column contains numeric data where expected.
    
    Args:
        df: DataFrame to check
        
    Returns:
        List of warning messages
    """
    warnings = []
    
    # Check for non-numeric values in value column
    try:
        numeric_cast = df.select(
            pl.col("value").cast(pl.Float64, strict=False).alias("numeric_value")
        )
        
        null_count = numeric_cast.select(
            pl.col("numeric_value").is_null().sum()
        ).item()
        
        if null_count > 0:
            warnings.append(f"{null_count} rows have non-numeric values that may cause issues")
            
    except Exception:
        warnings.append("Unable to validate numeric values in 'value' column")
    
    return warnings


def check_future_dates(df: pl.DataFrame) -> List[str]:
    """
    Check for observation dates in the future.
    
    Args:
        df: DataFrame to check
        
    Returns:
        List of warning messages
    """
    warnings = []
    
    try:
        # Parse datetime and compare with current time
        future_check = df.select([
            pl.col("obs_datetime").str.strptime(pl.Datetime, "%Y-%m-%dT%H:%M:%SZ", strict=False)
            .gt(pl.datetime("now"))
            .alias("is_future")
        ])
        
        future_count = future_check.select(
            pl.col("is_future").sum()
        ).item()
        
        if future_count > 0:
            warnings.append(f"{future_count} observations have future dates")
            
    except Exception:
        # Try alternative datetime parsing
        try:
            future_check = df.select([
                pl.col("obs_datetime").str.strptime(pl.Datetime, "%Y-%m-%dT%H:%M:%S", strict=False)
                .gt(pl.datetime("now"))
                .alias("is_future")
            ])
            
            future_count = future_check.select(
                pl.col("is_future").sum()
            ).item()
            
            if future_count > 0:
                warnings.append(f"{future_count} observations have future dates")
                
        except Exception:
            warnings.append("Unable to validate observation dates")
    
    return warnings


def load_and_validate_csv(csv_path: str) -> Dict[str, Any]:
    """
    Load CSV file and validate its structure.
    
    Args:
        csv_path: Path to CSV file
        
    Returns:
        Dictionary with load and validation results
    """
    try:
        # Load CSV with Polars
        df = pl.read_csv(csv_path)
        
        # Validate the loaded data
        validation_result = validate_dataframe(df)
        
        return {
            "loaded": True,
            "row_count": df.shape[0],
            "column_count": df.shape[1],
            **validation_result
        }
        
    except Exception as e:
        return {
            "loaded": False,
            "error": f"Failed to load CSV: {str(e)}",
            "row_count": 0,
            "column_count": 0,
            "valid": False,
            "errors": [str(e)],
            "warnings": [],
            "validated_df": None
        }
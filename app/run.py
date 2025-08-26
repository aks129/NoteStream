"""Main application runner for the FHIR observation mapping pipeline."""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List

# Import all the modules we need
from app.config import settings
from app.validate.dataframe_checks import load_and_validate_csv
from app.mapping.loader import load_mapping_spec, validate_mapping_spec
from app.mapping.apply import map_row_to_observation
from app.validate.fhir_checks import batch_validate_observations, generate_validation_report
from app.persist.fhir_files import (
    write_observations_ndjson,
    write_transaction_bundle,
    write_validation_log,
    write_processing_summary
)
from app.persist.postgres import run_bulk_insert_sync
from app.persist.hapi_client import post_observations_to_hapi, HapiFhirClient
from app.models.observation_builder import ObservationBuilder

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def process_pipeline(
    csv_path: str,
    yaml_path: str,
    output_dir: str,
    skip_postgres: bool = False,
    skip_hapi: bool = False
) -> Dict[str, Any]:
    """
    Run the complete FHIR observation mapping pipeline.
    
    Args:
        csv_path: Path to input CSV file
        yaml_path: Path to mapping YAML file
        output_dir: Output directory for files
        skip_postgres: Skip PostgreSQL insertion
        skip_hapi: Skip HAPI FHIR posting
        
    Returns:
        Dictionary with processing results
    """
    start_time = datetime.now()
    logger.info("Starting FHIR observation mapping pipeline")
    
    results = {
        "start_time": start_time.isoformat(),
        "input_csv": csv_path,
        "mapping_yaml": yaml_path,
        "output_dir": output_dir,
        "stages": {}
    }
    
    try:
        # Stage 1: Load and validate CSV
        logger.info("Stage 1: Loading and validating CSV data")
        csv_result = load_and_validate_csv(csv_path)
        results["stages"]["csv_validation"] = csv_result
        
        if not csv_result["loaded"]:
            error_msg = f"CSV loading failed: {csv_result.get('error', 'Unknown loading error')}"
            logger.error(error_msg)
            results["success"] = False
            results["error"] = error_msg
            return results
            
        if not csv_result["valid"]:
            errors = csv_result.get("errors", [])
            warnings = csv_result.get("warnings", [])
            error_msg = f"CSV validation failed with {len(errors)} errors and {len(warnings)} warnings"
            logger.error(error_msg)
            for error in errors[:5]:  # Show first 5 errors
                logger.error(f"  - {error}")
            results["success"] = False
            results["error"] = error_msg
            return results
        
        logger.info(f"Successfully loaded {csv_result['row_count']} rows from CSV")
        validated_df = csv_result["validated_df"]
        
        # Stage 2: Load mapping specification
        logger.info("Stage 2: Loading mapping specification")
        try:
            mapping_spec = load_mapping_spec(yaml_path)
            spec_issues = validate_mapping_spec(mapping_spec)
            
            results["stages"]["mapping_spec"] = {
                "loaded": True,
                "resource_type": mapping_spec.resource_type,
                "field_count": len(mapping_spec.field_mappings),
                "validation_issues": spec_issues
            }
            
            if spec_issues:
                logger.warning(f"Mapping specification issues: {spec_issues}")
            
        except Exception as e:
            error_msg = f"Failed to load mapping specification: {e}"
            logger.error(error_msg)
            results["success"] = False
            results["error"] = error_msg
            return results
        
        # Stage 3: Apply mapping transformations
        logger.info("Stage 3: Applying mapping transformations")
        observation_data = []
        mapping_errors = []
        
        # Convert Polars DataFrame to list of dictionaries
        rows = validated_df.to_dicts()
        
        for i, row in enumerate(rows):
            try:
                obs_dict = map_row_to_observation(row, mapping_spec)
                observation_data.append(obs_dict)
            except Exception as e:
                error_msg = f"Row {i}: {str(e)}"
                mapping_errors.append(error_msg)
                logger.warning(f"Mapping failed for row {i}: {e}")
        
        results["stages"]["mapping"] = {
            "input_rows": len(rows),
            "mapped_successfully": len(observation_data),
            "mapping_errors": len(mapping_errors),
            "error_details": mapping_errors[:10]  # First 10 errors
        }
        
        logger.info(f"Successfully mapped {len(observation_data)} observations")
        
        if not observation_data:
            error_msg = "No observations were successfully mapped"
            logger.error(error_msg)
            results["success"] = False
            results["error"] = error_msg
            return results
        
        # Stage 4: FHIR validation
        logger.info("Stage 4: Validating FHIR resources")
        valid_observations, fhir_errors = batch_validate_observations(observation_data)
        
        validation_report = generate_validation_report(
            len(observation_data), 
            valid_observations, 
            fhir_errors
        )
        
        results["stages"]["fhir_validation"] = {
            "total_observations": len(observation_data),
            "valid_observations": len(valid_observations),
            "validation_errors": len(fhir_errors),
            "success_rate": (len(valid_observations) / len(observation_data)) * 100 if observation_data else 0
        }
        
        logger.info(f"FHIR validation: {len(valid_observations)}/{len(observation_data)} observations valid")
        
        if not valid_observations:
            error_msg = "No valid FHIR observations after validation"
            logger.error(error_msg)
            results["success"] = False
            results["error"] = error_msg
            return results
        
        # Stage 5: File persistence
        logger.info("Stage 5: Writing FHIR files")
        try:
            # Write NDJSON
            ndjson_path = write_observations_ndjson(valid_observations, output_dir)
            
            # Write transaction bundle
            bundle_path = write_transaction_bundle(valid_observations, output_dir)
            
            # Write validation errors if any
            error_log_path = ""
            if fhir_errors:
                error_log_path = write_validation_log(fhir_errors, output_dir)
            
            results["stages"]["file_output"] = {
                "ndjson_file": ndjson_path,
                "bundle_file": bundle_path,
                "error_log_file": error_log_path,
                "observations_written": len(valid_observations)
            }
            
        except Exception as e:
            error_msg = f"File writing failed: {e}"
            logger.error(error_msg)
            results["stages"]["file_output"] = {"error": error_msg}
        
        # Stage 6: PostgreSQL persistence (optional)
        postgres_result = None
        if not skip_postgres:
            logger.info("Stage 6: Loading to PostgreSQL")
            try:
                postgres_result = run_bulk_insert_sync(valid_observations)
                results["stages"]["postgres"] = postgres_result
                logger.info(f"Inserted {postgres_result['inserted_count']} observations to PostgreSQL")
            except Exception as e:
                error_msg = f"PostgreSQL insertion failed: {e}"
                logger.warning(error_msg)
                results["stages"]["postgres"] = {"error": error_msg}
        else:
            logger.info("Stage 6: Skipping PostgreSQL (disabled)")
            results["stages"]["postgres"] = {"skipped": True}
        
        # Stage 7: HAPI FHIR posting (optional)
        hapi_result = None
        if not skip_hapi:
            logger.info("Stage 7: Posting to HAPI FHIR server")
            try:
                bundle = ObservationBuilder.build_transaction_bundle(valid_observations)
                hapi_result = post_observations_to_hapi(bundle)
                
                if hapi_result:
                    results["stages"]["hapi_fhir"] = hapi_result
                    if hapi_result["success"]:
                        logger.info("Successfully posted bundle to HAPI FHIR")
                    else:
                        logger.warning(f"HAPI FHIR posting failed: {hapi_result.get('error', 'Unknown error')}")
                else:
                    logger.info("HAPI FHIR not configured, skipping")
                    results["stages"]["hapi_fhir"] = {"skipped": "not_configured"}
                    
            except Exception as e:
                error_msg = f"HAPI FHIR posting failed: {e}"
                logger.warning(error_msg)
                results["stages"]["hapi_fhir"] = {"error": error_msg}
        else:
            logger.info("Stage 7: Skipping HAPI FHIR (disabled)")
            results["stages"]["hapi_fhir"] = {"skipped": True}
        
        # Final summary
        end_time = datetime.now()
        duration = end_time - start_time
        
        results.update({
            "success": True,
            "end_time": end_time.isoformat(),
            "duration_seconds": duration.total_seconds(),
            "summary": {
                "input_rows": csv_result["row_count"],
                "mapped_observations": len(observation_data),
                "valid_fhir_observations": len(valid_observations),
                "files_written": 2 + (1 if fhir_errors else 0),
                "postgres_inserted": postgres_result["inserted_count"] if postgres_result else 0,
                "hapi_posted": hapi_result["success"] if hapi_result else False
            }
        })
        
        logger.info(f"Pipeline completed successfully in {duration.total_seconds():.2f} seconds")
        logger.info(validation_report)
        
        # Write processing summary
        try:
            write_processing_summary(results, output_dir)
        except Exception as e:
            logger.warning(f"Failed to write processing summary: {e}")
        
        return results
        
    except Exception as e:
        end_time = datetime.now()
        duration = end_time - start_time
        
        error_msg = f"Pipeline failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        results.update({
            "success": False,
            "error": error_msg,
            "end_time": end_time.isoformat(),
            "duration_seconds": duration.total_seconds()
        })
        
        return results


def print_summary(results: Dict[str, Any]) -> None:
    """Print a human-readable summary of the pipeline results."""
    print("\n" + "="*60)
    print("FHIR Observation Mapping Pipeline Results")
    print("="*60)
    
    if results["success"]:
        summary = results["summary"]
        print(f"✓ Status: SUCCESS")
        print(f"✓ Input rows processed: {summary['input_rows']}")
        print(f"✓ Observations mapped: {summary['mapped_observations']}")  
        print(f"✓ Valid FHIR resources: {summary['valid_fhir_observations']}")
        print(f"✓ Files written: {summary['files_written']}")
        print(f"✓ PostgreSQL records: {summary['postgres_inserted']}")
        print(f"✓ HAPI FHIR posted: {'Yes' if summary['hapi_posted'] else 'No/Skipped'}")
        print(f"✓ Duration: {results['duration_seconds']:.2f} seconds")
        
        # Show file outputs
        file_stage = results["stages"].get("file_output", {})
        if "ndjson_file" in file_stage:
            print(f"\nFiles created:")
            print(f"  - NDJSON: {file_stage['ndjson_file']}")
            print(f"  - Bundle: {file_stage['bundle_file']}")
            if file_stage.get("error_log_file"):
                print(f"  - Error log: {file_stage['error_log_file']}")
    else:
        print(f"✗ Status: FAILED")
        print(f"✗ Error: {results.get('error', 'Unknown error')}")
        duration = results.get('duration_seconds', 0)
        print(f"✗ Duration: {duration:.2f} seconds")
    
    print("="*60)


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="FHIR Observation Mapping Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m app.run                           # Use default files
  python -m app.run --csv data.csv           # Custom CSV file
  python -m app.run --skip-postgres          # Skip database insertion
  python -m app.run --skip-hapi              # Skip HAPI FHIR posting
        """
    )
    
    parser.add_argument(
        "--csv",
        default=settings.input_csv_path,
        help=f"Input CSV file (default: {settings.input_csv_path})"
    )
    
    parser.add_argument(
        "--yaml",
        default=settings.mapping_yaml_path,
        help=f"Mapping YAML file (default: {settings.mapping_yaml_path})"
    )
    
    parser.add_argument(
        "--output",
        default=settings.output_dir,
        help=f"Output directory (default: {settings.output_dir})"
    )
    
    parser.add_argument(
        "--skip-postgres",
        action="store_true",
        help="Skip PostgreSQL insertion"
    )
    
    parser.add_argument(
        "--skip-hapi", 
        action="store_true",
        help="Skip HAPI FHIR server posting"
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging"
    )
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logging.getLogger("app").setLevel(logging.DEBUG)
    
    # Validate input files exist
    csv_path = Path(args.csv)
    yaml_path = Path(args.yaml)
    
    if not csv_path.exists():
        print(f"Error: CSV file not found: {csv_path}")
        sys.exit(1)
    
    if not yaml_path.exists():
        print(f"Error: YAML file not found: {yaml_path}")
        sys.exit(1)
    
    # Run the pipeline
    results = process_pipeline(
        csv_path=str(csv_path),
        yaml_path=str(yaml_path),
        output_dir=args.output,
        skip_postgres=args.skip_postgres,
        skip_hapi=args.skip_hapi
    )
    
    # Print summary
    print_summary(results)
    
    # Exit with appropriate code
    sys.exit(0 if results["success"] else 1)


if __name__ == "__main__":
    main()
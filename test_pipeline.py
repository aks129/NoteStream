#!/usr/bin/env python3
"""Simple test script to verify the FHIR mapping pipeline works."""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from app.validate.dataframe_checks import load_and_validate_csv
from app.mapping.loader import load_mapping_spec
from app.mapping.apply import map_row_to_observation
from app.validate.fhir_checks import validate_fhir_observation
from app.models.observation_builder import ObservationBuilder
import polars as pl


def test_basic_pipeline():
    """Test the basic pipeline functionality."""
    print("=== Testing FHIR Mapping Pipeline ===\n")
    
    try:
        # Test 1: Load CSV
        print("1. Testing CSV loading...")
        csv_result = load_and_validate_csv("app/io/sample_input.csv")
        print(f"   Debug: csv_result keys = {csv_result.keys()}")
        print(f"   Debug: validated_df type = {type(csv_result.get('validated_df'))}")
        if csv_result["loaded"]:
            print(f"   ✓ Successfully loaded {csv_result['row_count']} rows")
        else:
            print(f"   ✗ Failed to load CSV: {csv_result.get('error')}")
            return False
        
        # Test 2: Load mapping spec
        print("\n2. Testing mapping specification...")
        try:
            mapping_spec = load_mapping_spec("app/io/mapping.yaml")
            print(f"   ✓ Successfully loaded mapping with {len(mapping_spec.field_mappings)} fields")
        except Exception as e:
            print(f"   ✗ Failed to load mapping: {e}")
            return False
        
        # Test 3: Apply mapping to first row
        print("\n3. Testing data transformation...")
        try:
            # Get first row data
            df = pl.read_csv("app/io/sample_input.csv")
            first_row = df.row(0, named=True)
            
            # Apply mapping
            obs_dict = map_row_to_observation(first_row, mapping_spec)
            print(f"   ✓ Successfully mapped observation with ID: {obs_dict.get('id')}")
        except Exception as e:
            print(f"   ✗ Failed to apply mapping: {e}")
            return False
        
        # Test 4: FHIR validation
        print("\n4. Testing FHIR validation...")
        try:
            validation_result = validate_fhir_observation(obs_dict)
            if validation_result["valid"]:
                print("   ✓ FHIR validation passed")
            else:
                print(f"   ✗ FHIR validation failed: {validation_result['errors']}")
                return False
        except Exception as e:
            print(f"   ✗ FHIR validation error: {e}")
            return False
        
        # Test 5: FHIR resource building
        print("\n5. Testing FHIR resource building...")
        try:
            observation = validation_result["observation"]
            json_output = ObservationBuilder.to_json(observation)
            print(f"   ✓ Successfully built FHIR JSON ({len(json_output)} characters)")
        except Exception as e:
            print(f"   ✗ Failed to build FHIR resource: {e}")
            return False
        
        print("\n=== All tests passed! ===")
        print(f"\nSample FHIR Observation:\n{json_output[:500]}...")
        return True
        
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = test_basic_pipeline()
    sys.exit(0 if success else 1)
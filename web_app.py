import os
import json
import tempfile
import zipfile
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file, flash, redirect, url_for
from werkzeug.utils import secure_filename
import logging

# Import our FHIR pipeline components
from app.validate.dataframe_checks import load_and_validate_csv
from app.mapping.loader import load_mapping_spec, validate_mapping_spec
from app.mapping.apply import map_row_to_observation
from app.validate.fhir_checks import batch_validate_observations, generate_validation_report
from app.models.observation_builder import ObservationBuilder
from app.persist.fhir_files import write_observations_ndjson, write_transaction_bundle
import polars as pl

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# Create Flask app
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-key-change-in-production")

# Configuration
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'csv'}
MAX_FILE_SIZE = 16 * 1024 * 1024  # 16MB max file size

# Ensure upload directory exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    """Check if file extension is allowed."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    """Main page with the FHIR CSV processing interface."""
    return render_template('fhir_pipeline.html')

@app.route('/faq')
def faq():
    """Technical documentation and FAQ page."""
    return render_template('faq.html')

@app.route('/upload_csv', methods=['POST'])
def upload_csv():
    """Handle CSV file upload and initial validation."""
    try:
        if 'csv_file' not in request.files:
            return jsonify({'success': False, 'error': 'No file uploaded'}), 400
        
        file = request.files['csv_file']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'No file selected'}), 400
        
        if not allowed_file(file.filename):
            return jsonify({'success': False, 'error': 'Only CSV files are allowed'}), 400
        
        # Save uploaded file
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{timestamp}_{filename}"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)
        
        # Validate the CSV
        csv_result = load_and_validate_csv(filepath)
        
        # Store the filepath in session-like storage for later use
        # In a real app, you'd use proper session management
        app.config['CURRENT_CSV_PATH'] = filepath
        
        # Remove DataFrame from result for JSON serialization
        validation_result = {
            'loaded': csv_result.get('loaded'),
            'row_count': csv_result.get('row_count'),
            'column_count': csv_result.get('column_count'),
            'valid': csv_result.get('valid'),
            'errors': csv_result.get('errors', []),
            'warnings': csv_result.get('warnings', [])
        }
        
        return jsonify({
            'success': True,
            'filename': file.filename,
            'filepath': filename,
            'validation': validation_result
        })
        
    except Exception as e:
        logger.error(f"CSV upload error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/process_pipeline', methods=['POST'])
def process_pipeline():
    """Process the complete FHIR mapping pipeline."""
    try:
        # Get current CSV path
        csv_path = app.config.get('CURRENT_CSV_PATH')
        if not csv_path or not os.path.exists(csv_path):
            return jsonify({'success': False, 'error': 'No valid CSV file found. Please upload a file first.'}), 400
        
        # Load mapping specification
        yaml_path = "app/io/mapping.yaml"
        try:
            mapping_spec = load_mapping_spec(yaml_path)
            spec_issues = validate_mapping_spec(mapping_spec)
        except Exception as e:
            return jsonify({'success': False, 'error': f'Failed to load mapping specification: {str(e)}'}), 500
        
        # Load and validate CSV again
        csv_result = load_and_validate_csv(csv_path)
        if not csv_result["loaded"] or not csv_result["valid"]:
            return jsonify({
                'success': False, 
                'error': f'CSV validation failed: {csv_result.get("error", "Unknown error")}',
                'details': csv_result
            }), 400
        
        validated_df = csv_result["validated_df"]
        
        # Apply mapping transformations
        observation_data = []
        mapping_errors = []
        
        rows = validated_df.to_dicts()
        for i, row in enumerate(rows):
            try:
                obs_dict = map_row_to_observation(row, mapping_spec)
                observation_data.append(obs_dict)
            except Exception as e:
                mapping_errors.append(f"Row {i}: {str(e)}")
        
        if not observation_data:
            return jsonify({
                'success': False,
                'error': 'No observations were successfully mapped',
                'mapping_errors': mapping_errors
            }), 400
        
        # FHIR validation
        valid_observations, fhir_errors = batch_validate_observations(observation_data)
        
        # Generate validation report
        validation_report = generate_validation_report(
            len(observation_data), 
            valid_observations, 
            fhir_errors
        )
        
        # Prepare results
        results = {
            'success': True,
            'input_rows': len(rows),
            'mapped_observations': len(observation_data),
            'valid_observations': len(valid_observations),
            'mapping_errors': mapping_errors[:10],  # First 10 errors
            'fhir_errors': fhir_errors[:10],  # First 10 errors
            'validation_report': validation_report,
            'mapping_spec_issues': spec_issues,
            'success_rate': (len(valid_observations) / len(observation_data)) * 100 if observation_data else 0
        }
        
        # Store valid observations for download
        app.config['VALID_OBSERVATIONS'] = valid_observations
        app.config['ALL_OBSERVATIONS'] = observation_data
        
        return jsonify(results)
        
    except Exception as e:
        logger.error(f"Pipeline processing error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/get_transformation_view')
def get_transformation_view():
    """Get source CSV data and transformed FHIR data for comparison."""
    try:
        csv_path = app.config.get('CURRENT_CSV_PATH')
        if not csv_path or not os.path.exists(csv_path):
            return jsonify({'success': False, 'error': 'No CSV file available'}), 400
        
        observations = app.config.get('ALL_OBSERVATIONS', [])
        if not observations:
            return jsonify({'success': False, 'error': 'No observations available'}), 400
        
        # Read the original CSV data
        import polars as pl
        df = pl.read_csv(csv_path)
        csv_data = df.to_dicts()
        
        # Get first few rows for comparison
        comparison_data = []
        for i, (csv_row, obs_dict) in enumerate(zip(csv_data[:3], observations[:3])):
            try:
                # Convert observation to FHIR resource for JSON display
                from fhir.resources.observation import Observation
                if isinstance(obs_dict, dict):
                    fhir_obs = Observation(**obs_dict)
                else:
                    fhir_obs = obs_dict
                
                fhir_json = ObservationBuilder.to_json(fhir_obs)
                
                comparison_data.append({
                    'index': i + 1,
                    'csv_data': csv_row,
                    'fhir_json': fhir_json,
                    'key_mappings': extract_key_mappings(csv_row, obs_dict)
                })
            except Exception as e:
                logger.warning(f"Error creating transformation view for row {i}: {e}")
                continue
        
        return jsonify({
            'success': True,
            'transformations': comparison_data,
            'csv_headers': list(csv_data[0].keys()) if csv_data else []
        })
        
    except Exception as e:
        logger.error(f"Transformation view error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

def extract_key_mappings(csv_row, obs_dict):
    """Extract key field mappings for display."""
    if isinstance(obs_dict, dict):
        mappings = []
        
        # Patient ID mapping
        if 'patient_id' in csv_row and 'subject' in obs_dict:
            mappings.append({
                'csv_field': 'patient_id',
                'csv_value': csv_row['patient_id'],
                'fhir_path': 'subject.reference',
                'fhir_value': obs_dict['subject'].get('reference', '')
            })
        
        # LOINC code mapping
        if 'loinc' in csv_row and 'code' in obs_dict:
            mappings.append({
                'csv_field': 'loinc',
                'csv_value': csv_row['loinc'],
                'fhir_path': 'code.coding[0].code',
                'fhir_value': obs_dict['code']['coding'][0].get('code', '') if obs_dict['code'].get('coding') else ''
            })
        
        # Value mapping
        if 'value' in csv_row and 'valueQuantity' in obs_dict:
            mappings.append({
                'csv_field': 'value',
                'csv_value': csv_row['value'],
                'fhir_path': 'valueQuantity.value',
                'fhir_value': obs_dict['valueQuantity'].get('value', '')
            })
        
        # Unit mapping
        if 'unit' in csv_row and 'valueQuantity' in obs_dict:
            mappings.append({
                'csv_field': 'unit',
                'csv_value': csv_row['unit'],
                'fhir_path': 'valueQuantity.unit',
                'fhir_value': obs_dict['valueQuantity'].get('unit', '')
            })
        
        return mappings
    
    return []

@app.route('/preview_observations')
def preview_observations():
    """Get a preview of the generated observations."""
    try:
        observations = app.config.get('ALL_OBSERVATIONS', [])
        if not observations:
            return jsonify({'success': False, 'error': 'No observations available'}), 400
        
        # Return first 3 observations as preview
        preview_data = []
        for obs in observations[:3]:
            try:
                # Convert to FHIR resource for preview
                from fhir.resources.observation import Observation
                fhir_obs = Observation(**obs)
                json_output = ObservationBuilder.to_json(fhir_obs)
                preview_data.append({
                    'id': obs.get('id', 'N/A'),
                    'patient_ref': obs.get('subject', {}).get('reference', 'N/A'),
                    'code': obs.get('code', {}).get('coding', [{}])[0].get('code', 'N/A'),
                    'value': obs.get('valueQuantity', {}).get('value', 'N/A'),
                    'unit': obs.get('valueQuantity', {}).get('unit', 'N/A'),
                    'json': json_output
                })
            except Exception as e:
                logger.warning(f"Error creating preview for observation: {e}")
                continue
        
        return jsonify({'success': True, 'observations': preview_data})
        
    except Exception as e:
        logger.error(f"Preview error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/download_results')
def download_results():
    """Download all generated FHIR files as a ZIP archive."""
    try:
        observations = app.config.get('VALID_OBSERVATIONS', [])
        if not observations:
            return jsonify({'success': False, 'error': 'No observations available for download'}), 400
        
        # Create temporary directory for files
        with tempfile.TemporaryDirectory() as temp_dir:
            # Generate NDJSON file
            ndjson_path = os.path.join(temp_dir, 'observations.ndjson')
            with open(ndjson_path, 'w') as f:
                for obs_dict in observations:
                    from fhir.resources.observation import Observation
                    if isinstance(obs_dict, dict):
                        fhir_obs = Observation(**obs_dict)
                    else:
                        fhir_obs = obs_dict  # Already an Observation object
                    ndjson_line = ObservationBuilder.to_ndjson_line(fhir_obs)
                    f.write(ndjson_line + '\n')
            
            # Generate transaction bundle
            bundle_path = os.path.join(temp_dir, 'transaction_bundle.json')
            entries = []
            for obs_dict in observations:
                from fhir.resources.observation import Observation
                if isinstance(obs_dict, dict):
                    fhir_obs = Observation(**obs_dict)
                    resource_dict = fhir_obs.dict(exclude_none=True)
                else:
                    resource_dict = obs_dict.dict(exclude_none=True) if hasattr(obs_dict, 'dict') else obs_dict
                    
                entries.append({
                    "resource": resource_dict,
                    "request": {
                        "method": "POST",
                        "url": "Observation"
                    }
                })
            
            bundle = {
                "resourceType": "Bundle",
                "id": f"fhir-observations-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
                "type": "transaction",
                "entry": entries
            }
            
            with open(bundle_path, 'w') as f:
                json.dump(bundle, f, indent=2)
            
            # Create summary file
            summary_path = os.path.join(temp_dir, 'processing_summary.json')
            summary = {
                "processed_at": datetime.now().isoformat(),
                "total_observations": len(observations),
                "files_included": [
                    "observations.ndjson - FHIR Observations in NDJSON format",
                    "transaction_bundle.json - FHIR Transaction Bundle",
                    "processing_summary.json - This summary file"
                ]
            }
            
            with open(summary_path, 'w') as f:
                json.dump(summary, f, indent=2)
            
            # Create ZIP file
            zip_path = os.path.join(temp_dir, 'fhir_results.zip')
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                zipf.write(ndjson_path, 'observations.ndjson')
                zipf.write(bundle_path, 'transaction_bundle.json')
                zipf.write(summary_path, 'processing_summary.json')
            
            return send_file(
                zip_path,
                as_attachment=True,
                download_name=f'fhir_observations_{datetime.now().strftime("%Y%m%d_%H%M%S")}.zip',
                mimetype='application/zip'
            )
            
    except Exception as e:
        logger.error(f"Download error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/try_sample')
def try_sample():
    """Load the sample CSV file for demonstration."""
    try:
        sample_path = "app/io/sample_input.csv"
        if not os.path.exists(sample_path):
            return jsonify({'success': False, 'error': 'Sample file not found'}), 404
        
        # Copy sample to uploads directory with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{timestamp}_sample_input.csv"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        
        import shutil
        shutil.copy2(sample_path, filepath)
        
        # Validate the sample CSV
        csv_result = load_and_validate_csv(filepath)
        
        # Store the filepath for later use
        app.config['CURRENT_CSV_PATH'] = filepath
        
        # Remove DataFrame from result for JSON serialization
        validation_result = {
            'loaded': csv_result.get('loaded'),
            'row_count': csv_result.get('row_count'),
            'column_count': csv_result.get('column_count'),
            'valid': csv_result.get('valid'),
            'errors': csv_result.get('errors', []),
            'warnings': csv_result.get('warnings', [])
        }
        
        return jsonify({
            'success': True,
            'filename': 'sample_input.csv',
            'filepath': filename,
            'validation': validation_result,
            'is_sample': True
        })
        
    except Exception as e:
        logger.error(f"Sample file error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/mapping_spec')
def get_mapping_spec():
    """Get the current mapping specification for display."""
    try:
        yaml_path = "app/io/mapping.yaml"
        with open(yaml_path, 'r') as f:
            yaml_content = f.read()
        
        mapping_spec = load_mapping_spec(yaml_path)
        spec_issues = validate_mapping_spec(mapping_spec)
        
        return jsonify({
            'success': True,
            'yaml_content': yaml_content,
            'resource_type': mapping_spec.resource_type,
            'field_count': len(mapping_spec.field_mappings),
            'validation_issues': spec_issues
        })
        
    except Exception as e:
        logger.error(f"Mapping spec error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
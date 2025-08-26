import os
import json
import logging
from flask import Flask, render_template, request, jsonify
from fhir_mapper import map_to_fhir

# Configure logging
logging.basicConfig(level=logging.DEBUG)

# Create the app
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-key-change-in-production")

@app.route('/')
def index():
    """Main page with the FHIR mapper interface"""
    return render_template('index.html')

@app.route('/map', methods=['POST'])
def map_data():
    """Process the mapping from nucleus JSON to FHIR format"""
    try:
        # Get JSON data from the request
        input_data = request.get_json()
        
        if not input_data or 'nucleus_json' not in input_data:
            return jsonify({
                'success': False,
                'error': 'No JSON data provided'
            }), 400
        
        nucleus_json_str = input_data['nucleus_json']
        
        # Parse the nucleus JSON
        try:
            nucleus_data = json.loads(nucleus_json_str)
        except json.JSONDecodeError as e:
            return jsonify({
                'success': False,
                'error': f'Invalid JSON format: {str(e)}'
            }), 400
        
        # Apply the mapping
        try:
            fhir_resource = map_to_fhir(nucleus_data)
            return jsonify({
                'success': True,
                'fhir_json': json.dumps(fhir_resource, indent=2)
            })
        except Exception as e:
            logging.error(f"Mapping error: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'Mapping failed: {str(e)}'
            }), 500
            
    except Exception as e:
        logging.error(f"Unexpected error: {str(e)}")
        return jsonify({
            'success': False,
            'error': f'An unexpected error occurred: {str(e)}'
        }), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)

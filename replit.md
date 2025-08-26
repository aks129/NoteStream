# Overview

This is a Flask web application that converts custom healthcare data in "nucleus" JSON format into standardized FHIR (Fast Healthcare Interoperability Resources) US Core Patient resources. The application provides a simple web interface where users can input nucleus-formatted JSON data and receive the corresponding FHIR-compliant JSON output. It serves as both a data transformation tool and a validation system for healthcare interoperability standards.

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Frontend Architecture
- **Single Page Application**: Built with vanilla HTML, CSS, and JavaScript using Bootstrap for styling
- **Dark Theme UI**: Leverages Bootstrap's dark theme with custom CSS enhancements
- **Interactive JSON Editor**: Uses Prism.js for syntax highlighting in JSON text areas
- **Real-time Validation**: Provides immediate feedback on mapping success/failure with visual indicators
- **Example Data Loading**: Includes preloaded sample nucleus JSON data for testing purposes

## Backend Architecture
- **Flask Framework**: Lightweight Python web framework handling HTTP requests and responses
- **Modular Design**: Separates mapping logic into dedicated `fhir_mapper.py` module
- **RESTful API Endpoint**: Single `/map` POST endpoint for data transformation
- **Error Handling**: Comprehensive error handling for JSON parsing and mapping failures
- **Logging**: Built-in debug logging for troubleshooting

## Data Transformation Layer
- **Nucleus to FHIR Mapping**: Custom mapping function that transforms proprietary healthcare data format to FHIR US Core Patient resources
- **Schema Validation**: Validates required fields like patient_id before processing
- **Type Safety**: Uses Python type hints for better code maintainability
- **FHIR Compliance**: Outputs conform to FHIR US Core Patient profile specifications

## Design Patterns
- **Separation of Concerns**: Clear separation between web interface, API layer, and mapping logic
- **Error-First Design**: Prioritizes error handling and user feedback
- **Configuration Management**: Uses environment variables for sensitive configuration like session secrets

# External Dependencies

## Frontend Libraries
- **Bootstrap 5**: UI framework for responsive design and dark theme support
- **Prism.js**: Syntax highlighting library for JSON code display
- **Font Awesome**: Icon library for UI enhancements

## Python Libraries
- **Flask**: Web application framework
- **JSON**: Built-in Python library for JSON parsing and serialization

## FHIR Standards
- **FHIR US Core Profile**: Target output format following HL7 FHIR US Core Patient resource specifications
- **HL7 FHIR**: Healthcare interoperability standard for data exchange

## Development Tools
- **Python Logging**: Built-in logging system for debugging and monitoring
- **Environment Variables**: Configuration management for deployment flexibility

## Potential Future Integrations
- **FHIR Validator Services**: External validation endpoints for FHIR compliance checking
- **Healthcare Data Sources**: Integration points for various healthcare data formats
- **Database Storage**: Potential for storing transformation results and audit logs
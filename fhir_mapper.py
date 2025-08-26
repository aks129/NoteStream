"""
FHIR Mapper - Maps nucleus healthcare data format to FHIR US Core Patient resources
"""
import json
from datetime import datetime
from typing import Dict, Any, Optional

def map_to_fhir(nucleus_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Maps nucleus format healthcare data to FHIR US Core Patient resource
    
    Args:
        nucleus_data: Dictionary containing nucleus format healthcare data
        
    Returns:
        Dictionary representing FHIR US Core Patient resource
        
    Raises:
        ValueError: If required fields are missing or invalid
    """
    
    # Initialize FHIR Patient resource structure
    fhir_resource = {
        "resourceType": "Patient",
        "meta": {
            "profile": [
                "http://hl7.org/fhir/us/core/StructureDefinition/us-core-patient"
            ]
        }
    }
    
    # Extract demographics section
    demographics = nucleus_data.get('demographics', {})
    personal_info = demographics.get('personal_info', {})
    
    # Map patient ID (required)
    patient_id = personal_info.get('patient_id')
    if not patient_id:
        raise ValueError("Missing required field: demographics.personal_info.patient_id")
    fhir_resource['id'] = str(patient_id)
    
    # Map identifiers
    identifiers = []
    if patient_id:
        identifiers.append({
            "use": "usual",
            "system": "http://hospital.smarthealthit.org",
            "value": str(patient_id)
        })
    
    # Add MRN if present
    mrn = personal_info.get('medical_record_number')
    if mrn:
        identifiers.append({
            "use": "usual",
            "type": {
                "coding": [{
                    "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                    "code": "MR",
                    "display": "Medical Record Number"
                }]
            },
            "system": "http://hospital.smarthealthit.org",
            "value": str(mrn)
        })
    
    if identifiers:
        fhir_resource['identifier'] = identifiers
    
    # Map name
    name_info = personal_info.get('name', {})
    if name_info:
        names = []
        family_name = name_info.get('family_name') or name_info.get('last_name')
        given_names = []
        
        first_name = name_info.get('given_name') or name_info.get('first_name')
        if first_name:
            given_names.append(first_name)
            
        middle_name = name_info.get('middle_name')
        if middle_name:
            given_names.append(middle_name)
        
        if family_name or given_names:
            name_entry = {"use": "official"}
            if family_name:
                name_entry['family'] = family_name
            if given_names:
                name_entry['given'] = given_names
            names.append(name_entry)
            
        if names:
            fhir_resource['name'] = names
    
    # Map birth date
    birth_date = personal_info.get('date_of_birth') or personal_info.get('birth_date')
    if birth_date:
        # Handle different date formats
        try:
            if isinstance(birth_date, str):
                # Try to parse various date formats
                for date_format in ['%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%Y-%m-%dT%H:%M:%S']:
                    try:
                        parsed_date = datetime.strptime(birth_date, date_format)
                        fhir_resource['birthDate'] = parsed_date.strftime('%Y-%m-%d')
                        break
                    except ValueError:
                        continue
                else:
                    # If no format matches, use as-is (assuming it's already in correct format)
                    fhir_resource['birthDate'] = birth_date
            else:
                fhir_resource['birthDate'] = str(birth_date)
        except Exception as e:
            raise ValueError(f"Invalid birth date format: {birth_date}")
    
    # Map gender
    gender = personal_info.get('gender') or personal_info.get('sex')
    if gender:
        gender_lower = str(gender).lower()
        gender_mapping = {
            'male': 'male',
            'm': 'male',
            'female': 'female',
            'f': 'female',
            'other': 'other',
            'unknown': 'unknown'
        }
        mapped_gender = gender_mapping.get(gender_lower, 'unknown')
        fhir_resource['gender'] = mapped_gender
    
    # Map addresses
    address_info = personal_info.get('address', {})
    if address_info:
        addresses = []
        address_entry = {"use": "home", "type": "both"}
        
        # Build address line
        line = []
        if address_info.get('street_address'):
            line.append(address_info['street_address'])
        if address_info.get('apartment') or address_info.get('unit'):
            apt = address_info.get('apartment') or address_info.get('unit')
            line.append(f"Apt {apt}")
        
        if line:
            address_entry['line'] = line
        
        if address_info.get('city'):
            address_entry['city'] = address_info['city']
        if address_info.get('state'):
            address_entry['state'] = address_info['state']
        if address_info.get('postal_code') or address_info.get('zip_code'):
            postal_code = address_info.get('postal_code') or address_info.get('zip_code')
            address_entry['postalCode'] = str(postal_code)
        if address_info.get('country'):
            address_entry['country'] = address_info['country']
        
        addresses.append(address_entry)
        fhir_resource['address'] = addresses
    
    # Map contact information
    telecoms = []
    
    # Phone numbers
    phone = personal_info.get('phone') or personal_info.get('phone_number')
    if phone:
        telecoms.append({
            "system": "phone",
            "value": str(phone),
            "use": "home"
        })
    
    mobile = personal_info.get('mobile') or personal_info.get('cell_phone')
    if mobile:
        telecoms.append({
            "system": "phone",
            "value": str(mobile),
            "use": "mobile"
        })
    
    # Email
    email = personal_info.get('email') or personal_info.get('email_address')
    if email:
        telecoms.append({
            "system": "email",
            "value": str(email),
            "use": "home"
        })
    
    if telecoms:
        fhir_resource['telecom'] = telecoms
    
    # Map marital status
    marital_status = personal_info.get('marital_status')
    if marital_status:
        marital_mapping = {
            'single': 'S',
            'married': 'M',
            'divorced': 'D',
            'widowed': 'W',
            'separated': 'L',
            'unknown': 'UNK'
        }
        status_code = marital_mapping.get(str(marital_status).lower(), 'UNK')
        fhir_resource['maritalStatus'] = {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/v3-MaritalStatus",
                "code": status_code
            }]
        }
    
    # Map race and ethnicity (US Core extensions)
    race = personal_info.get('race')
    ethnicity = personal_info.get('ethnicity')
    
    extensions = []
    
    if race:
        race_extension = {
            "url": "http://hl7.org/fhir/us/core/StructureDefinition/us-core-race",
            "extension": [{
                "url": "text",
                "valueString": str(race)
            }]
        }
        extensions.append(race_extension)
    
    if ethnicity:
        ethnicity_extension = {
            "url": "http://hl7.org/fhir/us/core/StructureDefinition/us-core-ethnicity", 
            "extension": [{
                "url": "text",
                "valueString": str(ethnicity)
            }]
        }
        extensions.append(ethnicity_extension)
    
    if extensions:
        fhir_resource['extension'] = extensions
    
    # Map active status
    active = personal_info.get('active')
    if active is not None:
        fhir_resource['active'] = bool(active)
    else:
        fhir_resource['active'] = True  # Default to active
    
    return fhir_resource


def validate_fhir_resource(fhir_resource: Dict[str, Any]) -> Dict[str, Any]:
    """
    Basic validation of FHIR resource structure
    
    Args:
        fhir_resource: FHIR resource to validate
        
    Returns:
        Dictionary with validation results
    """
    errors = []
    warnings = []
    
    # Check required fields
    if not fhir_resource.get('resourceType'):
        errors.append("Missing required field: resourceType")
    elif fhir_resource['resourceType'] != 'Patient':
        errors.append(f"Invalid resourceType: {fhir_resource['resourceType']}, expected 'Patient'")
    
    if not fhir_resource.get('id'):
        errors.append("Missing required field: id")
    
    # Check US Core profile requirements
    if not fhir_resource.get('name'):
        warnings.append("US Core Patient profile recommends including patient name")
    
    if not fhir_resource.get('gender'):
        warnings.append("US Core Patient profile recommends including gender")
    
    # Check identifier format
    if fhir_resource.get('identifier'):
        for idx, identifier in enumerate(fhir_resource['identifier']):
            if not identifier.get('value'):
                errors.append(f"Identifier {idx} missing required 'value' field")
    
    return {
        'valid': len(errors) == 0,
        'errors': errors,
        'warnings': warnings
    }

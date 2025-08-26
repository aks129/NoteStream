// FHIR Mapper Application JavaScript

// Example nucleus JSON data for demonstration
const exampleNucleusData = {
    "demographics": {
        "personal_info": {
            "patient_id": "12345",
            "medical_record_number": "MRN789456",
            "name": {
                "first_name": "John",
                "middle_name": "William",
                "last_name": "Doe"
            },
            "date_of_birth": "1985-03-15",
            "gender": "male",
            "address": {
                "street_address": "123 Main Street",
                "apartment": "Apt 4B",
                "city": "Boston",
                "state": "MA",
                "postal_code": "02101",
                "country": "US"
            },
            "phone": "555-123-4567",
            "email": "john.doe@example.com",
            "marital_status": "married",
            "race": "White",
            "ethnicity": "Not Hispanic or Latino"
        }
    }
};

/**
 * Load example data into the input textarea
 */
function loadExample() {
    const inputArea = document.getElementById('nucleusInput');
    inputArea.value = JSON.stringify(exampleNucleusData, null, 2);
    
    // Show a brief success message
    showAlert('Example data loaded successfully!', 'success', 3000);
}

/**
 * Map nucleus JSON to FHIR format
 */
async function mapToFHIR() {
    const inputArea = document.getElementById('nucleusInput');
    const outputArea = document.getElementById('fhirOutput');
    const mapButton = document.getElementById('mapButton');
    const loadingSpinner = document.querySelector('.loading-spinner');
    const copyButton = document.getElementById('copyButton');
    const alertContainer = document.getElementById('alertContainer');
    
    // Clear previous results
    clearAlerts();
    hideValidationResults();
    updateStatusIndicator('', '');
    
    const nucleusJson = inputArea.value.trim();
    
    if (!nucleusJson) {
        showAlert('Please enter nucleus JSON data before mapping.', 'warning');
        return;
    }
    
    // Validate JSON syntax first
    try {
        JSON.parse(nucleusJson);
    } catch (e) {
        showAlert(`Invalid JSON syntax: ${e.message}`, 'danger');
        updateStatusIndicator('error', 'Invalid JSON');
        return;
    }
    
    // Show loading state
    mapButton.disabled = true;
    loadingSpinner.style.display = 'block';
    outputArea.value = '';
    copyButton.style.display = 'none';
    
    try {
        const response = await fetch('/map', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                nucleus_json: nucleusJson
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            // Display the FHIR JSON
            outputArea.value = result.fhir_json;
            copyButton.style.display = 'inline-block';
            
            // Show success message
            showAlert('Mapping completed successfully!', 'success');
            updateStatusIndicator('success', 'Mapping successful');
            
            // Validate the result
            validateFHIRResult(JSON.parse(result.fhir_json));
            
        } else {
            // Show error message
            showAlert(`Mapping failed: ${result.error}`, 'danger');
            updateStatusIndicator('error', 'Mapping failed');
            outputArea.value = `Error: ${result.error}`;
        }
        
    } catch (error) {
        console.error('Error during mapping:', error);
        showAlert(`Network error: ${error.message}`, 'danger');
        updateStatusIndicator('error', 'Network error');
        outputArea.value = `Network Error: ${error.message}`;
    } finally {
        // Hide loading state
        mapButton.disabled = false;
        loadingSpinner.style.display = 'none';
    }
}

/**
 * Copy FHIR output to clipboard
 */
async function copyToClipboard() {
    const outputArea = document.getElementById('fhirOutput');
    const copyButton = document.getElementById('copyButton');
    
    if (!outputArea.value) {
        showAlert('No content to copy.', 'warning');
        return;
    }
    
    try {
        await navigator.clipboard.writeText(outputArea.value);
        
        // Visual feedback
        const originalText = copyButton.innerHTML;
        copyButton.innerHTML = '<i class="fas fa-check me-2"></i>Copied!';
        copyButton.classList.remove('btn-outline-secondary');
        copyButton.classList.add('btn-success');
        
        setTimeout(() => {
            copyButton.innerHTML = originalText;
            copyButton.classList.remove('btn-success');
            copyButton.classList.add('btn-outline-secondary');
        }, 2000);
        
        showAlert('FHIR JSON copied to clipboard!', 'success', 3000);
        
    } catch (error) {
        console.error('Failed to copy to clipboard:', error);
        
        // Fallback: select text for manual copying
        outputArea.select();
        outputArea.setSelectionRange(0, 99999); // For mobile devices
        
        showAlert('Please copy the selected text manually.', 'info');
    }
}

/**
 * Show alert message
 */
function showAlert(message, type = 'info', autoHide = 0) {
    const alertContainer = document.getElementById('alertContainer');
    const alertId = 'alert-' + Date.now();
    
    const alertHtml = `
        <div id="${alertId}" class="alert alert-${type} alert-dismissible fade show" role="alert">
            <i class="fas fa-${getAlertIcon(type)} me-2"></i>
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
        </div>
    `;
    
    alertContainer.insertAdjacentHTML('beforeend', alertHtml);
    
    // Auto-hide if specified
    if (autoHide > 0) {
        setTimeout(() => {
            const alertElement = document.getElementById(alertId);
            if (alertElement) {
                const alert = new bootstrap.Alert(alertElement);
                alert.close();
            }
        }, autoHide);
    }
}

/**
 * Get appropriate icon for alert type
 */
function getAlertIcon(type) {
    const icons = {
        'success': 'check-circle',
        'danger': 'exclamation-triangle',
        'warning': 'exclamation-triangle',
        'info': 'info-circle'
    };
    return icons[type] || 'info-circle';
}

/**
 * Clear all alert messages
 */
function clearAlerts() {
    const alertContainer = document.getElementById('alertContainer');
    alertContainer.innerHTML = '';
}

/**
 * Update status indicator
 */
function updateStatusIndicator(status, text) {
    const indicator = document.getElementById('statusIndicator');
    const statusIndicator = indicator.querySelector('.status-indicator');
    const statusText = document.getElementById('statusText');
    
    if (!status || !text) {
        indicator.style.display = 'none';
        return;
    }
    
    indicator.style.display = 'inline';
    statusText.textContent = text;
    
    // Remove existing status classes
    statusIndicator.classList.remove('status-success', 'status-error', 'status-warning');
    
    // Add appropriate class
    if (status === 'success') {
        statusIndicator.classList.add('status-success');
    } else if (status === 'error') {
        statusIndicator.classList.add('status-error');
    } else if (status === 'warning') {
        statusIndicator.classList.add('status-warning');
    }
}

/**
 * Basic FHIR validation
 */
function validateFHIRResult(fhirResource) {
    const validationSection = document.getElementById('validationSection');
    const validationResults = document.getElementById('validationResults');
    
    const errors = [];
    const warnings = [];
    const info = [];
    
    // Basic structure validation
    if (!fhirResource.resourceType) {
        errors.push('Missing required field: resourceType');
    } else if (fhirResource.resourceType !== 'Patient') {
        errors.push(`Invalid resourceType: ${fhirResource.resourceType}, expected 'Patient'`);
    }
    
    if (!fhirResource.id) {
        errors.push('Missing required field: id');
    }
    
    // US Core recommendations
    if (!fhirResource.name || fhirResource.name.length === 0) {
        warnings.push('US Core Patient profile recommends including patient name');
    }
    
    if (!fhirResource.gender) {
        warnings.push('US Core Patient profile recommends including gender');
    }
    
    if (!fhirResource.birthDate) {
        warnings.push('Birth date not specified');
    }
    
    // Success information
    if (fhirResource.identifier && fhirResource.identifier.length > 0) {
        info.push(`${fhirResource.identifier.length} identifier(s) mapped successfully`);
    }
    
    if (fhirResource.telecom && fhirResource.telecom.length > 0) {
        info.push(`${fhirResource.telecom.length} contact method(s) mapped successfully`);
    }
    
    if (fhirResource.address && fhirResource.address.length > 0) {
        info.push(`${fhirResource.address.length} address(es) mapped successfully`);
    }
    
    // Display results
    let resultsHtml = '';
    
    if (errors.length === 0 && warnings.length === 0) {
        resultsHtml += `
            <div class="alert alert-success">
                <i class="fas fa-check-circle me-2"></i>
                <strong>Validation Successful!</strong> The FHIR resource appears to be well-formed.
            </div>
        `;
    }
    
    if (errors.length > 0) {
        resultsHtml += `
            <div class="alert alert-danger">
                <h6><i class="fas fa-times-circle me-2"></i>Errors:</h6>
                <ul class="mb-0">
                    ${errors.map(error => `<li>${error}</li>`).join('')}
                </ul>
            </div>
        `;
    }
    
    if (warnings.length > 0) {
        resultsHtml += `
            <div class="alert alert-warning">
                <h6><i class="fas fa-exclamation-triangle me-2"></i>Warnings:</h6>
                <ul class="mb-0">
                    ${warnings.map(warning => `<li>${warning}</li>`).join('')}
                </ul>
            </div>
        `;
    }
    
    if (info.length > 0) {
        resultsHtml += `
            <div class="alert alert-info">
                <h6><i class="fas fa-info-circle me-2"></i>Mapping Summary:</h6>
                <ul class="mb-0">
                    ${info.map(item => `<li>${item}</li>`).join('')}
                </ul>
            </div>
        `;
    }
    
    validationResults.innerHTML = resultsHtml;
    validationSection.style.display = 'block';
}

/**
 * Hide validation results
 */
function hideValidationResults() {
    const validationSection = document.getElementById('validationSection');
    validationSection.style.display = 'none';
}

// Event listeners
document.addEventListener('DOMContentLoaded', function() {
    // Allow Enter key in textareas but Ctrl+Enter to submit
    document.getElementById('nucleusInput').addEventListener('keydown', function(e) {
        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            mapToFHIR();
        }
    });
    
    // Auto-resize textareas based on content
    const textareas = document.querySelectorAll('textarea');
    textareas.forEach(textarea => {
        textarea.addEventListener('input', function() {
            // Auto-resize logic could go here if needed
        });
    });
});

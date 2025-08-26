"""Optional HAPI FHIR server client for posting transaction bundles."""

import logging
from typing import Optional, Dict, Any
import requests
from fhir.resources.bundle import Bundle
from app.models.observation_builder import ObservationBuilder
from app.config import settings

logger = logging.getLogger(__name__)


class HapiFhirClient:
    """Client for interacting with HAPI FHIR server."""
    
    def __init__(self, base_url: Optional[str] = None):
        """
        Initialize HAPI FHIR client.
        
        Args:
            base_url: Base URL of the HAPI FHIR server
        """
        self.base_url = base_url or settings.hapi_base_url
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/fhir+json',
            'Accept': 'application/fhir+json'
        })
    
    def is_configured(self) -> bool:
        """
        Check if HAPI FHIR client is configured.
        
        Returns:
            True if base URL is configured, False otherwise
        """
        return bool(self.base_url)
    
    def post_bundle(self, bundle: Bundle, timeout: int = 30) -> Dict[str, Any]:
        """
        POST transaction bundle to HAPI FHIR server.
        
        Args:
            bundle: FHIR transaction Bundle
            timeout: Request timeout in seconds
            
        Returns:
            Dictionary with response details
            
        Raises:
            requests.RequestException: If HTTP request fails
        """
        if not self.is_configured():
            raise ValueError("HAPI FHIR server URL not configured")
        
        try:
            # Serialize bundle to JSON
            bundle_json = ObservationBuilder.to_json(bundle)
            
            # POST to HAPI FHIR server root (for transaction bundles)
            response = self.session.post(
                self.base_url,
                data=bundle_json,
                timeout=timeout
            )
            
            # Parse response
            result = {
                "success": response.status_code in [200, 201],
                "status_code": response.status_code,
                "url": self.base_url,
                "bundle_entries": len(bundle.entry) if bundle.entry else 0
            }
            
            if response.status_code in [200, 201]:
                logger.info(f"Successfully posted bundle to HAPI FHIR: {response.status_code}")
                try:
                    result["response_data"] = response.json()
                except Exception:
                    result["response_data"] = response.text[:500]  # First 500 chars if not JSON
            else:
                logger.error(f"HAPI FHIR post failed: {response.status_code} - {response.text}")
                result["error"] = f"HTTP {response.status_code}: {response.text[:500]}"
            
            return result
            
        except requests.exceptions.Timeout:
            error_msg = f"Timeout posting to HAPI FHIR server: {self.base_url}"
            logger.error(error_msg)
            return {
                "success": False,
                "error": error_msg,
                "url": self.base_url,
                "bundle_entries": len(bundle.entry) if bundle.entry else 0
            }
        
        except requests.exceptions.RequestException as e:
            error_msg = f"Request failed to HAPI FHIR server: {str(e)}"
            logger.error(error_msg)
            return {
                "success": False,
                "error": error_msg,
                "url": self.base_url,
                "bundle_entries": len(bundle.entry) if bundle.entry else 0
            }
        
        except Exception as e:
            error_msg = f"Unexpected error posting to HAPI FHIR: {str(e)}"
            logger.error(error_msg)
            return {
                "success": False,
                "error": error_msg,
                "url": self.base_url,
                "bundle_entries": len(bundle.entry) if bundle.entry else 0
            }
    
    def health_check(self, timeout: int = 10) -> Dict[str, Any]:
        """
        Perform health check on HAPI FHIR server.
        
        Args:
            timeout: Request timeout in seconds
            
        Returns:
            Dictionary with health check results
        """
        if not self.is_configured():
            return {
                "healthy": False,
                "error": "HAPI FHIR server URL not configured"
            }
        
        try:
            # Try to get the server's capability statement
            metadata_url = f"{self.base_url.rstrip('/')}/metadata"
            response = self.session.get(metadata_url, timeout=timeout)
            
            return {
                "healthy": response.status_code == 200,
                "status_code": response.status_code,
                "url": metadata_url,
                "server_info": response.json().get("software", {}) if response.status_code == 200 else None
            }
            
        except Exception as e:
            return {
                "healthy": False,
                "error": f"Health check failed: {str(e)}",
                "url": self.base_url
            }


def post_observations_to_hapi(bundle: Bundle) -> Optional[Dict[str, Any]]:
    """
    Convenience function to post observations bundle to HAPI FHIR if configured.
    
    Args:
        bundle: FHIR transaction Bundle
        
    Returns:
        Response dictionary if HAPI is configured, None otherwise
    """
    client = HapiFhirClient()
    
    if not client.is_configured():
        logger.info("HAPI FHIR server not configured, skipping post")
        return None
    
    try:
        # Perform health check first
        health = client.health_check()
        if not health["healthy"]:
            logger.warning(f"HAPI FHIR server health check failed: {health.get('error', 'Unknown')}")
            return {
                "success": False,
                "error": f"Server health check failed: {health.get('error', 'Unknown')}",
                "url": client.base_url
            }
        
        # Post the bundle
        result = client.post_bundle(bundle)
        return result
        
    except Exception as e:
        logger.error(f"Failed to post to HAPI FHIR: {e}")
        return {
            "success": False,
            "error": f"Failed to post to HAPI FHIR: {str(e)}",
            "url": client.base_url
        }
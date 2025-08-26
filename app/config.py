"""Configuration management for the FHIR mapping pipeline."""

import os
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/fhir_demo"
    hapi_base_url: Optional[str] = None
    
    # File paths
    input_csv_path: str = "app/io/sample_input.csv"
    mapping_yaml_path: str = "app/io/mapping.yaml"
    output_dir: str = "app/io/out"
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
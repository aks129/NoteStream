"""PostgreSQL persistence for flattened observation analytics."""

import asyncio
import logging
from typing import List, Dict, Any
from datetime import datetime
import polars as pl
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text, Table, Column, String, Float, DateTime, JSON, MetaData, Index
from fhir.resources.observation import Observation
from app.config import settings

logger = logging.getLogger(__name__)

# Define table structure
metadata = MetaData()

obs_fact_table = Table(
    'obs_fact',
    metadata,
    Column('patient_id', String, nullable=False),
    Column('encounter_id', String, nullable=False), 
    Column('loinc_code', String, nullable=False),
    Column('value_num', Float, nullable=True),
    Column('unit', String, nullable=True),
    Column('effective_ts', DateTime, nullable=True),
    Column('status', String, nullable=False),
    Column('raw_fhir', JSON, nullable=False),
    
    # Add indexes for common queries
    Index('idx_obs_patient_loinc', 'patient_id', 'loinc_code'),
    Index('idx_obs_effective_ts', 'effective_ts'),
    Index('idx_obs_raw_fhir_gin', 'raw_fhir', postgresql_using='gin')  # GIN index for JSON queries
)


async def create_database_tables(engine):
    """
    Create database tables and indexes if they don't exist.
    
    Args:
        engine: SQLAlchemy async engine
    """
    try:
        async with engine.begin() as conn:
            # Create tables
            await conn.run_sync(metadata.create_all)
            logger.info("Database tables created successfully")
            
    except Exception as e:
        logger.error(f"Failed to create database tables: {e}")
        raise


def extract_analytics_data(observation: Observation) -> Dict[str, Any]:
    """
    Extract flattened analytics data from FHIR Observation.
    
    Args:
        observation: FHIR Observation resource
        
    Returns:
        Dictionary with flattened data for database insertion
    """
    # Extract patient ID from subject reference
    patient_id = None
    if observation.subject and observation.subject.reference:
        patient_id = observation.subject.reference.replace("Patient/", "")
    
    # Extract encounter ID from encounter reference
    encounter_id = None
    if hasattr(observation, 'encounter') and observation.encounter and observation.encounter.reference:
        encounter_id = observation.encounter.reference.replace("Encounter/", "")
    
    # Extract LOINC code
    loinc_code = None
    if observation.code and observation.code.coding:
        for coding in observation.code.coding:
            if coding.system == "http://loinc.org":
                loinc_code = coding.code
                break
    
    # Extract numeric value
    value_num = None
    unit = None
    if hasattr(observation, 'valueQuantity') and observation.valueQuantity:
        try:
            value_num = float(observation.valueQuantity.value)
            unit = observation.valueQuantity.unit
        except (ValueError, TypeError):
            pass
    
    # Extract effective datetime
    effective_ts = None
    if hasattr(observation, 'effectiveDateTime') and observation.effectiveDateTime:
        try:
            from app.util.dates import parse_iso_datetime
            effective_ts = parse_iso_datetime(observation.effectiveDateTime)
        except Exception:
            pass
    
    return {
        'patient_id': patient_id,
        'encounter_id': encounter_id,
        'loinc_code': loinc_code,
        'value_num': value_num,
        'unit': unit,
        'effective_ts': effective_ts,
        'status': observation.status,
        'raw_fhir': observation.model_dump(exclude_none=True)
    }


async def bulk_insert_observations(observations: List[Observation]) -> Dict[str, Any]:
    """
    Bulk insert observations into PostgreSQL analytics table.
    
    Args:
        observations: List of FHIR Observation resources
        
    Returns:
        Dictionary with insertion results
        
    Raises:
        Exception: If database operations fail
    """
    if not observations:
        return {"inserted_count": 0, "errors": []}
    
    # Create async engine and session
    engine = create_async_engine(settings.database_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    try:
        # Ensure tables exist
        await create_database_tables(engine)
        
        # Extract analytics data
        analytics_data = []
        extraction_errors = []
        
        for i, obs in enumerate(observations):
            try:
                data = extract_analytics_data(obs)
                analytics_data.append(data)
            except Exception as e:
                error_msg = f"Failed to extract analytics data from observation {i}: {e}"
                logger.warning(error_msg)
                extraction_errors.append(error_msg)
        
        if not analytics_data:
            return {
                "inserted_count": 0,
                "errors": extraction_errors + ["No valid analytics data to insert"]
            }
        
        # Bulk insert using raw SQL for better performance
        async with async_session() as session:
            insert_sql = text("""
                INSERT INTO obs_fact 
                (patient_id, encounter_id, loinc_code, value_num, unit, effective_ts, status, raw_fhir)
                VALUES 
                (:patient_id, :encounter_id, :loinc_code, :value_num, :unit, :effective_ts, :status, :raw_fhir)
            """)
            
            result = await session.execute(insert_sql, analytics_data)
            await session.commit()
            
            inserted_count = result.rowcount
            logger.info(f"Successfully inserted {inserted_count} observations into analytics table")
            
            return {
                "inserted_count": inserted_count,
                "errors": extraction_errors
            }
    
    except Exception as e:
        logger.error(f"Database insertion failed: {e}")
        raise Exception(f"Database insertion failed: {e}")
    
    finally:
        await engine.dispose()


async def query_observations_by_patient(patient_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    """
    Query observations for a specific patient.
    
    Args:
        patient_id: Patient identifier
        limit: Maximum number of results
        
    Returns:
        List of observation dictionaries
    """
    engine = create_async_engine(settings.database_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    try:
        async with async_session() as session:
            query_sql = text("""
                SELECT patient_id, encounter_id, loinc_code, value_num, unit, 
                       effective_ts, status, raw_fhir
                FROM obs_fact 
                WHERE patient_id = :patient_id
                ORDER BY effective_ts DESC
                LIMIT :limit
            """)
            
            result = await session.execute(query_sql, {"patient_id": patient_id, "limit": limit})
            rows = result.fetchall()
            
            return [dict(row._mapping) for row in rows]
    
    except Exception as e:
        logger.error(f"Query failed: {e}")
        raise
    
    finally:
        await engine.dispose()


def run_bulk_insert_sync(observations: List[Observation]) -> Dict[str, Any]:
    """
    Synchronous wrapper for bulk insert operation.
    
    Args:
        observations: List of FHIR Observation resources
        
    Returns:
        Dictionary with insertion results
    """
    return asyncio.run(bulk_insert_observations(observations))
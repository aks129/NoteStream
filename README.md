# FHIR Observation Mapping Pipeline

A Python application that transforms tabular clinical data into standardized FHIR Observation resources, validates them, and persists the results to multiple formats including NDJSON files, PostgreSQL database, and optionally HAPI FHIR server.

## Features

- 📊 **CSV to FHIR Mapping**: Transform clinical CSV data to FHIR Observation resources using YAML configuration
- ✅ **Multi-level Validation**: DataFrame schema validation and FHIR resource validation
- 💾 **Multiple Persistence Options**: NDJSON files, PostgreSQL analytics table, and HAPI FHIR server
- 🔧 **Configurable Mappings**: YAML-based field mapping with support for templates, constants, and transformations
- 🚀 **High Performance**: Built with Polars for fast data processing and async PostgreSQL operations
- 🧪 **Comprehensive Testing**: Full test coverage with pytest

## Architecture

```
app/
├── config.py              # Configuration management
├── run.py                 # Main CLI application
├── io/
│   ├── sample_input.csv   # Example input data
│   ├── mapping.yaml       # Field mapping specification
│   └── out/              # Output directory
├── mapping/
│   ├── loader.py         # YAML mapping loader
│   └── apply.py          # Mapping transformation engine
├── models/
│   └── observation_builder.py  # FHIR resource builder
├── validate/
│   ├── dataframe_checks.py     # Input data validation
│   └── fhir_checks.py          # FHIR resource validation
├── persist/
│   ├── fhir_files.py           # File output (NDJSON/JSON)
│   ├── postgres.py             # PostgreSQL persistence
│   └── hapi_client.py          # HAPI FHIR client
└── util/
    ├── ids.py                  # ID generation utilities
    └── dates.py                # Date parsing utilities
```

## Quick Start

### 1. Setup Environment

```bash
# Clone or create project directory
mkdir fhir-mapping-pipeline
cd fhir-mapping-pipeline

# Install dependencies
make dev
# or manually:
pip install -e ".[dev]"
```

### 2. Configure Database (Optional)

For PostgreSQL persistence, set up a database:

```bash
# Using Docker
docker run -d \
  --name postgres-fhir \
  -p 5432:5432 \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=fhir_demo \
  postgres:16

# Or use Replit's built-in PostgreSQL
```

### 3. Configure Environment

Copy and edit the environment file:

```bash
cp .env.example .env
# Edit .env with your database URL and optional HAPI FHIR server URL
```

### 4. Run the Pipeline

```bash
# Run with default sample data
make run

# Run with custom CSV file
python -m app.run --csv my_data.csv

# Skip PostgreSQL insertion
python -m app.run --skip-postgres

# Skip HAPI FHIR posting
python -m app.run --skip-hapi

# Verbose logging
python -m app.run --verbose
```

## Input Data Format

The pipeline expects CSV data with the following columns:

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| patient_id | string | Patient identifier | "12345" |
| encounter_id | string | Encounter identifier | "enc-001" |
| obs_datetime | string | ISO 8601 datetime | "2025-07-01T09:12:00Z" |
| loinc | string | LOINC code | "718-7" |
| system | string | Code system URL | "http://loinc.org" |
| value | string | Observation value | "13.4" |
| unit | string | Unit of measure | "g/dL" |
| status | string | Observation status | "final" |

### Sample CSV:
```csv
patient_id,encounter_id,obs_datetime,loinc,system,value,unit,status
12345,enc-001,2025-07-01T09:12:00Z,718-7,http://loinc.org,13.4,g/dL,final
12345,enc-001,2025-07-01T09:12:00Z,789-8,http://loinc.org,5.2,10*3/uL,final
67890,enc-777,2025-08-12T14:33:00Z,8310-5,http://loinc.org,37.2,C,final
```

## Mapping Configuration

The YAML mapping file defines how CSV fields map to FHIR Observation properties:

```yaml
# app/io/mapping.yaml
resourceType: Observation

id:
  from: ["patient_id", "loinc", "obs_datetime"]
  transform: "hash_join"  # Generate deterministic hash ID

status:
  from: "status"

code.coding[0].system:
  const: "http://loinc.org"

code.coding[0].code:
  from: "loinc"

subject.reference:
  template: "Patient/{patient_id}"  # Template interpolation

effectiveDateTime:
  from: "obs_datetime"

valueQuantity.value:
  from: "value"
  cast: "float"  # Type conversion

valueQuantity.unit:
  from: "unit"

meta.source:
  const: "particle-demo"
```

### Mapping Options:

- **`from`**: Map from CSV column (single field or array for transforms)
- **`const`**: Set constant value
- **`template`**: Interpolate template string with `{column}` placeholders
- **`cast`**: Type conversion (`float`, `int`, `str`)
- **`transform`**: Special transformations (`hash_join`)

## Output Files

The pipeline generates several output files in the `app/io/out/` directory:

- **`observations.ndjson`**: One FHIR Observation per line (NDJSON format)
- **`bundle.json`**: FHIR Transaction Bundle containing all observations
- **`validation_errors.json`**: Detailed validation error log (if any errors)
- **`processing_summary.json`**: Complete pipeline execution summary

## Database Schema

PostgreSQL analytics table (`obs_fact`):

```sql
CREATE TABLE obs_fact (
    patient_id TEXT,
    encounter_id TEXT,
    loinc_code TEXT,
    value_num DOUBLE PRECISION,
    unit TEXT,
    effective_ts TIMESTAMP,
    status TEXT,
    raw_fhir JSONB
);

-- Indexes for performance
CREATE INDEX idx_obs_patient_loinc ON obs_fact(patient_id, loinc_code);
CREATE INDEX idx_obs_effective_ts ON obs_fact(effective_ts);
CREATE INDEX idx_obs_raw_fhir_gin ON obs_fact USING gin(raw_fhir);
```

## Development

### Running Tests

```bash
make test
# or
pytest -v
```

### Code Formatting

```bash
make format
# or manually:
black app/ tests/
ruff --fix app/ tests/
```

### Code Linting

```bash
make lint
# or manually:
black --check app/ tests/
ruff app/ tests/
```

## Configuration Options

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | postgresql+asyncpg://... | PostgreSQL connection string |
| `HAPI_BASE_URL` | (empty) | HAPI FHIR server base URL |
| `INPUT_CSV_PATH` | app/io/sample_input.csv | Default input CSV file |
| `MAPPING_YAML_PATH` | app/io/mapping.yaml | Default mapping specification |
| `OUTPUT_DIR` | app/io/out | Output directory |

### Command Line Options

```bash
python -m app.run --help

Options:
  --csv CSV           Input CSV file path
  --yaml YAML         Mapping YAML file path  
  --output OUTPUT     Output directory
  --skip-postgres     Skip PostgreSQL insertion
  --skip-hapi         Skip HAPI FHIR posting
  --verbose, -v       Enable verbose logging
```

## FHIR Compliance

This pipeline generates FHIR R4 Observation resources that comply with:

- **FHIR R4 Specification**: Core FHIR resource structure
- **US Core Profile**: Recommended for US healthcare interoperability
- **LOINC Coding**: Standard laboratory and clinical codes
- **UCUM Units**: Unified Code for Units of Measure

## Switching to Pandas

To use Pandas instead of Polars, modify these files:

1. Update `pyproject.toml` dependencies:
```toml
dependencies = [
    "pandas>=2.0.0",        # Replace polars
    "pandera[pandas]>=0.17.0",  # Replace pandera[polars]
    # ... other dependencies
]
```

2. Update `app/validate/dataframe_checks.py`:
```python
import pandas as pd
import pandera as pa  # Instead of pandera.polars

# Replace Polars-specific code with Pandas equivalents
```

## FHIR Version Notes

This pipeline is pinned to **FHIR R4** via `fhir.resources==7.1.0`. To upgrade:

- **FHIR R4B**: Update to `fhir.resources>=7.2.0`
- **FHIR R5**: Update to latest version and test compatibility

## Performance Considerations

- **Batch Size**: Process thousands of observations efficiently
- **Memory Usage**: Polars uses lazy evaluation for large datasets
- **Database**: Bulk inserts with async operations
- **Concurrency**: Single-threaded but optimized for I/O operations

## Troubleshooting

### Common Issues

1. **Database Connection Fails**
   ```bash
   # Check if PostgreSQL is running
   docker ps
   # Verify connection string in .env file
   ```

2. **YAML Parsing Errors**
   ```bash
   # Validate YAML syntax
   python -c "import yaml; yaml.safe_load(open('app/io/mapping.yaml'))"
   ```

3. **CSV Schema Validation Fails**
   ```bash
   # Check CSV headers and data types
   python -c "import polars as pl; print(pl.read_csv('your_file.csv').dtypes)"
   ```

4. **FHIR Validation Errors**
   - Check required fields: `id`, `status`, `code`
   - Verify LOINC codes and system URLs
   - Ensure datetime formats are ISO 8601

### Logging

Enable verbose logging to debug issues:

```bash
python -m app.run --verbose
```

This shows detailed information about each pipeline stage including data validation, mapping transformations, and persistence operations.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make changes with tests
4. Run `make format && make lint && make test`
5. Submit a pull request

## License

MIT License - See LICENSE file for details.
"""Pytest fixtures for VAT automation tests."""

import tempfile
from pathlib import Path

import pytest
import yaml


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_config_dict():
    """Sample configuration dictionary."""
    return {
        "paths": {
            "base_folder": "~/Desktop/vat-receipts",
            "credentials_dir": "./credentials",
        },
        "accounts": [
            {"name": "primary", "token_file": "token1.json", "email": "test1@gmail.com"},
            {"name": "secondary", "token_file": "token2.json", "email": "test2@gmail.com"},
        ],
        "processing": {
            "min_match_score": 0.5,
            "blocked_senders": ["spam@example.com"],
            "attachment_types": [".pdf", ".png"],
        },
        "output": {
            "date_format": "%Y-%m-%d",
            "records_filename": "{year_month}_records.md",
            "failures_filename": "failures.md",
        },
    }


@pytest.fixture
def sample_reference_dict():
    """Sample reference data dictionary."""
    return {
        "providers": [
            {
                "name": "AWS",
                "domains": ["aws.amazon.com"],
                "keywords": ["Amazon Web Services", "AWS"],
                "cost_type": "Cloud Infrastructure",
            },
            {
                "name": "Notion",
                "domains": ["notion.so"],
                "keywords": ["Notion"],
                "cost_type": "SaaS Subscription",
            },
        ],
        "keywords": {
            "primary": ["invoice", "receipt", "billing"],
            "secondary": ["statement"],
        },
        "cost_type_map": {
            "default": "Uncategorized",
            "rules": [
                {"pattern": "cloud|hosting", "cost_type": "Cloud Infrastructure"},
            ],
        },
        "amount_patterns": [
            {"pattern": r"(?:\$|USD)\s*([\d,]+(?:\.\d{2})?)", "currency": "USD"},
        ],
    }


@pytest.fixture
def sample_config_file(temp_dir, sample_config_dict):
    """Create a sample config.yaml file."""
    config_path = temp_dir / "config.yaml"
    with open(config_path, "w") as f:
        yaml.dump(sample_config_dict, f)
    return config_path


@pytest.fixture
def sample_reference_file(temp_dir, sample_reference_dict):
    """Create a sample reference_data.yaml file."""
    ref_path = temp_dir / "reference_data.yaml"
    with open(ref_path, "w") as f:
        yaml.dump(sample_reference_dict, f)
    return ref_path

"""Tests for configuration loading."""

from pathlib import Path

import pytest

from vat_automation.config import (
    AppConfig,
    ReferenceData,
    load_config,
    load_reference_data,
    load_yaml_file,
    validate_config,
)


class TestLoadYamlFile:
    """Tests for load_yaml_file function."""

    def test_load_valid_yaml(self, sample_config_file):
        """Test loading a valid YAML file."""
        data = load_yaml_file(sample_config_file)
        assert "paths" in data
        assert "accounts" in data

    def test_load_nonexistent_file(self, temp_dir):
        """Test loading a nonexistent file raises error."""
        with pytest.raises(FileNotFoundError):
            load_yaml_file(temp_dir / "nonexistent.yaml")

    def test_load_empty_yaml(self, temp_dir):
        """Test loading an empty YAML file returns empty dict."""
        empty_file = temp_dir / "empty.yaml"
        empty_file.write_text("")
        data = load_yaml_file(empty_file)
        assert data == {}


class TestAppConfig:
    """Tests for AppConfig loading."""

    def test_from_dict(self, sample_config_dict):
        """Test creating AppConfig from dictionary."""
        config = AppConfig.from_dict(sample_config_dict)

        assert config.paths.base_folder == "~/Desktop/vat-receipts"
        assert config.paths.credentials_dir == "./credentials"
        assert len(config.accounts) == 2
        assert config.accounts[0].name == "primary"
        assert config.processing.min_match_score == 0.5
        assert ".pdf" in config.processing.attachment_types

    def test_load_config(self, sample_config_file):
        """Test loading config from file."""
        config = load_config(sample_config_file)

        assert config.paths.base_folder == "~/Desktop/vat-receipts"
        assert len(config.accounts) == 2

    def test_paths_expansion(self, sample_config_dict):
        """Test that paths are properly expanded."""
        config = AppConfig.from_dict(sample_config_dict)

        # Should expand ~ to home directory
        base_path = config.paths.base_folder_path
        assert "~" not in str(base_path)
        assert base_path.is_absolute() or str(base_path).startswith("/")


class TestReferenceData:
    """Tests for ReferenceData loading."""

    def test_from_dict(self, sample_reference_dict):
        """Test creating ReferenceData from dictionary."""
        ref_data = ReferenceData.from_dict(sample_reference_dict)

        assert len(ref_data.providers) == 2
        assert ref_data.providers[0].name == "AWS"
        assert "invoice" in ref_data.keywords_primary
        assert "statement" in ref_data.keywords_secondary
        assert ref_data.cost_type_default == "Uncategorized"

    def test_load_reference_data(self, sample_reference_file):
        """Test loading reference data from file."""
        ref_data = load_reference_data(sample_reference_file)

        assert len(ref_data.providers) == 2
        assert len(ref_data.keywords_primary) == 3

    def test_get_all_keywords(self, sample_reference_dict):
        """Test getting all keywords combined."""
        ref_data = ReferenceData.from_dict(sample_reference_dict)

        all_keywords = ref_data.get_all_keywords()
        assert "invoice" in all_keywords
        assert "statement" in all_keywords
        assert len(all_keywords) == 4


class TestValidateConfig:
    """Tests for configuration validation."""

    def test_valid_config(self, sample_config_dict):
        """Test validation of a valid config."""
        config = AppConfig.from_dict(sample_config_dict)
        errors = validate_config(config)
        assert errors == []

    def test_missing_base_folder(self, sample_config_dict):
        """Test validation fails when base_folder is missing."""
        sample_config_dict["paths"]["base_folder"] = ""
        config = AppConfig.from_dict(sample_config_dict)
        errors = validate_config(config)
        assert any("base_folder" in e for e in errors)

    def test_no_accounts(self, sample_config_dict):
        """Test validation fails when no accounts configured."""
        sample_config_dict["accounts"] = []
        config = AppConfig.from_dict(sample_config_dict)
        errors = validate_config(config)
        assert any("account" in e.lower() for e in errors)

    def test_invalid_match_score(self, sample_config_dict):
        """Test validation fails for invalid match score."""
        sample_config_dict["processing"]["min_match_score"] = 1.5
        config = AppConfig.from_dict(sample_config_dict)
        errors = validate_config(config)
        assert any("match_score" in e for e in errors)

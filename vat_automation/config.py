"""Configuration loading and validation for VAT automation."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from vat_automation.utils.logger import get_logger


@dataclass
class AccountConfig:
    """Gmail account configuration."""

    name: str
    token_file: str
    email: str = ""


@dataclass
class PathsConfig:
    """Path configuration."""

    base_folder: str
    credentials_dir: str

    @property
    def base_folder_path(self) -> Path:
        """Get expanded base folder path."""
        return Path(self.base_folder).expanduser()

    @property
    def credentials_dir_path(self) -> Path:
        """Get expanded credentials directory path."""
        return Path(self.credentials_dir).expanduser()


@dataclass
class ProcessingConfig:
    """Processing configuration."""

    min_match_score: float = 0.3
    blocked_senders: list[str] = field(default_factory=list)
    attachment_types: list[str] = field(default_factory=lambda: [".pdf", ".png", ".jpg", ".jpeg"])


@dataclass
class OutputConfig:
    """Output configuration."""

    date_format: str = "%Y-%m-%d"
    records_filename: str = "{year_month}_records.md"
    failures_filename: str = "failures.md"


@dataclass
class AppConfig:
    """Main application configuration."""

    paths: PathsConfig
    accounts: list[AccountConfig]
    processing: ProcessingConfig
    output: OutputConfig

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        """Create AppConfig from dictionary."""
        paths = PathsConfig(**data.get("paths", {}))

        accounts = [
            AccountConfig(**acc) for acc in data.get("accounts", [])
        ]

        processing_data = data.get("processing", {})
        processing = ProcessingConfig(
            min_match_score=processing_data.get("min_match_score", 0.3),
            blocked_senders=processing_data.get("blocked_senders", []),
            attachment_types=processing_data.get("attachment_types", [".pdf", ".png", ".jpg", ".jpeg"]),
        )

        output_data = data.get("output", {})
        output = OutputConfig(
            date_format=output_data.get("date_format", "%Y-%m-%d"),
            records_filename=output_data.get("records_filename", "{year_month}_records.md"),
            failures_filename=output_data.get("failures_filename", "failures.md"),
        )

        return cls(paths=paths, accounts=accounts, processing=processing, output=output)


@dataclass
class ProviderConfig:
    """Provider/vendor configuration."""

    name: str
    domains: list[str]
    keywords: list[str]
    cost_type: str


@dataclass
class AmountPattern:
    """Amount parsing pattern."""

    pattern: str
    currency: str


@dataclass
class CostTypeRule:
    """Cost type mapping rule."""

    pattern: str
    cost_type: str


@dataclass
class ExpectedProvider:
    """Expected monthly provider that may not send email invoices."""

    name: str
    cost_type: str


@dataclass
class ReferenceData:
    """Reference data for email matching."""

    providers: list[ProviderConfig]
    keywords_primary: list[str]
    keywords_secondary: list[str]
    negative_keywords: list[str]
    cost_type_default: str
    cost_type_rules: list[CostTypeRule]
    amount_patterns: list[AmountPattern]
    expected_monthly_providers: list[ExpectedProvider]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReferenceData":
        """Create ReferenceData from dictionary."""
        providers = [
            ProviderConfig(
                name=p["name"],
                domains=p.get("domains", []),
                keywords=p.get("keywords", []),
                cost_type=p.get("cost_type", "Uncategorized"),
            )
            for p in data.get("providers", [])
        ]

        keywords = data.get("keywords", {})
        keywords_primary = keywords.get("primary", [])
        keywords_secondary = keywords.get("secondary", [])

        # Load negative keywords
        negative_keywords = data.get("negative_keywords", [])

        cost_type_map = data.get("cost_type_map", {})
        cost_type_default = cost_type_map.get("default", "Uncategorized")
        cost_type_rules = [
            CostTypeRule(pattern=r["pattern"], cost_type=r["cost_type"])
            for r in cost_type_map.get("rules", [])
        ]

        amount_patterns = [
            AmountPattern(pattern=p["pattern"], currency=p["currency"])
            for p in data.get("amount_patterns", [])
        ]

        expected_monthly_providers = [
            ExpectedProvider(name=p["name"], cost_type=p["cost_type"])
            for p in data.get("expected_monthly_providers", [])
        ]

        return cls(
            providers=providers,
            keywords_primary=keywords_primary,
            keywords_secondary=keywords_secondary,
            negative_keywords=negative_keywords,
            cost_type_default=cost_type_default,
            cost_type_rules=cost_type_rules,
            amount_patterns=amount_patterns,
            expected_monthly_providers=expected_monthly_providers,
        )

    def get_all_keywords(self) -> list[str]:
        """Get all keywords (primary + secondary)."""
        return self.keywords_primary + self.keywords_secondary


def load_yaml_file(file_path: Path) -> dict[str, Any]:
    """Load a YAML file and return its contents as a dictionary.

    Args:
        file_path: Path to the YAML file.

    Returns:
        Dictionary with YAML contents.

    Raises:
        FileNotFoundError: If the file doesn't exist.
        yaml.YAMLError: If the file is not valid YAML.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(config_path: Path | str | None = None) -> AppConfig:
    """Load application configuration from YAML file.

    Args:
        config_path: Path to config.yaml. If None, uses default location.

    Returns:
        AppConfig instance.
    """
    if config_path is None:
        config_path = Path(__file__).parent.parent / "config" / "config.yaml"
    else:
        config_path = Path(config_path)

    logger = get_logger()
    logger.debug(f"Loading config from: {config_path}")

    data = load_yaml_file(config_path)
    return AppConfig.from_dict(data)


def load_reference_data(ref_path: Path | str | None = None) -> ReferenceData:
    """Load reference data from YAML file.

    Args:
        ref_path: Path to reference_data.yaml. If None, uses default location.

    Returns:
        ReferenceData instance.
    """
    if ref_path is None:
        ref_path = Path(__file__).parent.parent / "config" / "reference_data.yaml"
    else:
        ref_path = Path(ref_path)

    logger = get_logger()
    logger.debug(f"Loading reference data from: {ref_path}")

    data = load_yaml_file(ref_path)
    return ReferenceData.from_dict(data)


def validate_config(config: AppConfig) -> list[str]:
    """Validate configuration and return list of errors.

    Args:
        config: AppConfig to validate.

    Returns:
        List of validation error messages (empty if valid).
    """
    errors = []

    # Check paths
    if not config.paths.base_folder:
        errors.append("paths.base_folder is required")

    if not config.paths.credentials_dir:
        errors.append("paths.credentials_dir is required")

    # Check accounts
    if not config.accounts:
        errors.append("At least one Gmail account must be configured")

    for i, account in enumerate(config.accounts):
        if not account.name:
            errors.append(f"accounts[{i}].name is required")
        if not account.token_file:
            errors.append(f"accounts[{i}].token_file is required")

    # Check processing
    if not 0.0 <= config.processing.min_match_score <= 1.0:
        errors.append("processing.min_match_score must be between 0.0 and 1.0")

    return errors


@dataclass
class NewProvider:
    """A newly detected provider to be added to reference data."""

    name: str
    domain: str
    sender_email: str
    subject: str


def add_new_providers_to_yaml(
    ref_path: Path | str | None,
    new_providers: list[NewProvider],
) -> int:
    """Add new providers to reference_data.yaml.

    Args:
        ref_path: Path to reference_data.yaml.
        new_providers: List of new providers to add.

    Returns:
        Number of providers added.
    """
    if not new_providers:
        return 0

    if ref_path is None:
        ref_path = Path(__file__).parent.parent / "config" / "reference_data.yaml"
    else:
        ref_path = Path(ref_path)

    logger = get_logger()

    # Load existing data
    data = load_yaml_file(ref_path)
    existing_providers = data.get("providers", [])

    # Get existing provider names and domains to avoid duplicates
    existing_names = {p.get("name", "").lower() for p in existing_providers}
    existing_domains = set()
    for p in existing_providers:
        for d in p.get("domains", []):
            existing_domains.add(d.lower())

    # Filter out providers that already exist
    providers_to_add = []
    for np in new_providers:
        if np.name.lower() in existing_names:
            continue
        if np.domain.lower() in existing_domains:
            continue
        providers_to_add.append(np)

    if not providers_to_add:
        return 0

    # Read the file as text to append at the right location
    with open(ref_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Find the providers section and append new providers
    # We'll append after the last provider entry before keywords section
    new_provider_yaml = "\n  # === NEW PROVIDERS (Please set correct cost_type) ===\n"

    for np in providers_to_add:
        new_provider_yaml += f'''  - name: "{np.name}"
    domains: ["{np.domain}"]
    keywords: ["{np.name}"]
    cost_type: "UNKNOWN"  # TODO: Change to R&D / 서버 / 마케팅 / IT / 임대료 / 사무실 / ETC

'''

    # Find where to insert (before "# Search Keywords" section)
    insert_marker = "# Search Keywords"
    if insert_marker in content:
        insert_pos = content.find(insert_marker)
        new_content = content[:insert_pos] + new_provider_yaml + content[insert_pos:]
    else:
        # Fallback: append at end of providers section
        new_content = content + new_provider_yaml

    # Write back
    with open(ref_path, "w", encoding="utf-8") as f:
        f.write(new_content)

    logger.info(f"Added {len(providers_to_add)} new providers to {ref_path}")

    return len(providers_to_add)

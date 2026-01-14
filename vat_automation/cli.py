"""Command-line interface for VAT automation."""

import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.table import Table

from vat_automation import __version__
from vat_automation.config import load_config, load_reference_data, validate_config
from vat_automation.gmail.auth import GmailAuth, GmailAuthError
from vat_automation.utils.logger import setup_logger

console = Console()


def get_config_path() -> Path:
    """Get the default config path."""
    return Path(__file__).parent.parent / "config" / "config.yaml"


def get_reference_path() -> Path:
    """Get the default reference data path."""
    return Path(__file__).parent.parent / "config" / "reference_data.yaml"


@click.group()
@click.version_option(version=__version__, prog_name="vat-automation")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
@click.pass_context
def cli(ctx: click.Context, verbose: bool) -> None:
    """VAT Purchase Evidence Automation CLI.

    Automate collection of VAT purchase evidence from Gmail accounts.
    """
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose
    setup_logger(verbose=verbose)


@cli.command()
@click.option(
    "--account",
    "-a",
    type=str,
    help="Account name to authenticate (default: all accounts)",
)
@click.option("--force", "-f", is_flag=True, help="Force re-authentication")
@click.pass_context
def auth(ctx: click.Context, account: Optional[str], force: bool) -> None:
    """Authenticate Gmail accounts.

    This command will open a browser for OAuth authentication.
    Run this before using other commands.
    """
    try:
        config = load_config(get_config_path())
    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)

    gmail_auth = GmailAuth(config.paths.credentials_dir)

    # Check if credentials.json exists
    if not gmail_auth.credentials_file.exists():
        console.print(
            "[red]Error:[/red] credentials.json not found.\n\n"
            "Please follow these steps:\n"
            "1. Go to Google Cloud Console (https://console.cloud.google.com)\n"
            "2. Create a project and enable Gmail API\n"
            "3. Create OAuth 2.0 credentials (Desktop app type)\n"
            "4. Download credentials.json to: "
            f"[cyan]{gmail_auth.credentials_file}[/cyan]"
        )
        sys.exit(1)

    # Determine which accounts to authenticate
    accounts_to_auth = config.accounts
    if account:
        accounts_to_auth = [acc for acc in config.accounts if acc.name == account]
        if not accounts_to_auth:
            console.print(f"[red]Error:[/red] Account '{account}' not found in config")
            sys.exit(1)

    for acc in accounts_to_auth:
        console.print(f"\n[bold]Authenticating account:[/bold] {acc.name} ({acc.email})")

        try:
            gmail_auth.authenticate(acc.token_file, force_new=force)
            console.print(f"  [green]✓[/green] Successfully authenticated")
        except GmailAuthError as e:
            console.print(f"  [red]✗[/red] Authentication failed: {e}")
            sys.exit(1)

    console.print("\n[green]All accounts authenticated successfully![/green]")


@cli.command("test-connection")
@click.option(
    "--account",
    "-a",
    type=str,
    help="Account name to test (default: all accounts)",
)
@click.pass_context
def test_connection(ctx: click.Context, account: Optional[str]) -> None:
    """Test connection to Gmail accounts.

    Verifies that authentication is working and shows account info.
    """
    try:
        config = load_config(get_config_path())
    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)

    gmail_auth = GmailAuth(config.paths.credentials_dir)

    # Determine which accounts to test
    accounts_to_test = config.accounts
    if account:
        accounts_to_test = [acc for acc in config.accounts if acc.name == account]
        if not accounts_to_test:
            console.print(f"[red]Error:[/red] Account '{account}' not found in config")
            sys.exit(1)

    table = Table(title="Gmail Connection Status")
    table.add_column("Account", style="cyan")
    table.add_column("Email", style="white")
    table.add_column("Status", style="white")
    table.add_column("Messages", style="white")

    all_success = True

    for acc in accounts_to_test:
        try:
            result = gmail_auth.test_connection(acc.token_file)
            table.add_row(
                acc.name,
                result["email"],
                "[green]Connected[/green]",
                f"{result['messages_total']:,}",
            )
        except GmailAuthError as e:
            table.add_row(
                acc.name,
                acc.email,
                f"[red]Failed[/red]",
                "-",
            )
            all_success = False

    console.print(table)

    if not all_success:
        console.print(
            "\n[yellow]Some accounts failed.[/yellow] "
            "Run [cyan]vat-automation auth[/cyan] to authenticate."
        )
        sys.exit(1)


@cli.command("list-providers")
@click.pass_context
def list_providers(ctx: click.Context) -> None:
    """List configured providers from reference data."""
    try:
        ref_data = load_reference_data(get_reference_path())
    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)

    table = Table(title="Configured Providers")
    table.add_column("Provider", style="cyan")
    table.add_column("Cost Type", style="yellow")
    table.add_column("Domains", style="white")
    table.add_column("Keywords", style="white")

    for provider in ref_data.providers:
        table.add_row(
            provider.name,
            provider.cost_type,
            ", ".join(provider.domains[:2]) + ("..." if len(provider.domains) > 2 else ""),
            ", ".join(provider.keywords[:2]) + ("..." if len(provider.keywords) > 2 else ""),
        )

    console.print(table)

    console.print(f"\n[bold]Keywords (Primary):[/bold] {len(ref_data.keywords_primary)}")
    console.print(f"[bold]Keywords (Secondary):[/bold] {len(ref_data.keywords_secondary)}")
    console.print(f"[bold]Cost Type Rules:[/bold] {len(ref_data.cost_type_rules)}")


@cli.command()
@click.option(
    "--month",
    "-m",
    type=str,
    required=True,
    help="Target month in YYYY-MM format (e.g., 2025-01)",
)
@click.option(
    "--account",
    "-a",
    type=str,
    help="Process only this account (default: all accounts)",
)
@click.option("--dry-run", is_flag=True, help="Preview without downloading files")
@click.pass_context
def run(
    ctx: click.Context,
    month: str,
    account: Optional[str],
    dry_run: bool,
) -> None:
    """Run VAT evidence collection for a specific month.

    Searches Gmail accounts for purchase evidence, downloads attachments,
    and generates a Markdown report.
    """
    import re

    from vat_automation.processor import VATProcessor

    # Validate month format
    if not re.match(r"^\d{4}-\d{2}$", month):
        console.print(
            "[red]Error:[/red] Invalid month format. Use YYYY-MM (e.g., 2025-01)"
        )
        sys.exit(1)

    try:
        config = load_config(get_config_path())
        ref_data = load_reference_data(get_reference_path())
    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)

    # Validate config
    errors = validate_config(config)
    if errors:
        console.print("[red]Configuration errors:[/red]")
        for error in errors:
            console.print(f"  • {error}")
        sys.exit(1)

    # Validate account filter if provided
    if account:
        account_names = [a.name for a in config.accounts]
        if account not in account_names:
            console.print(f"[red]Error:[/red] Account '{account}' not found.")
            console.print(f"Available accounts: {', '.join(account_names)}")
            sys.exit(1)

    if dry_run:
        console.print("[yellow]DRY RUN MODE[/yellow] - No files will be downloaded\n")

    console.print(f"[bold]Processing month:[/bold] {month}")
    console.print(f"[bold]Base folder:[/bold] {config.paths.base_folder_path}\n")

    # Run the processor
    processor = VATProcessor(config, ref_data, dry_run=dry_run)
    result = processor.process(month, account_filter=account)

    if not result.success:
        console.print(f"\n[red]Processing failed:[/red] {result.error}")
        sys.exit(1)

    if result.stats.records_created == 0:
        console.print("\n[yellow]No records were created.[/yellow]")
    else:
        console.print(f"\n[green]Successfully processed {month}![/green]")


if __name__ == "__main__":
    cli()

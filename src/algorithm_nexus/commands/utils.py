# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0

"""Utility functions for Algorithm Nexus CLI commands."""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import yaml

try:
    import typer
    from rich.console import Console
    from rich.table import Table
except ImportError:
    print(
        "Error: CLI dependencies are not installed.\n"
        "Please install them with: pip install algorithm-nexus[cli]",
        file=sys.stderr,
    )
    sys.exit(1)

from algorithm_nexus.models import AlgorithmNexusPackageConfig

console = Console()


@contextmanager
def quiet_consoles(*consoles: Console, enabled: bool = True) -> Iterator[None]:
    """Temporarily silence the given Rich consoles.

    Used to hide progress/log output so that only the final result (table, JSON
    or YAML) is printed. Each console's previous ``quiet`` state is restored on
    exit.

    Args:
        consoles: Consoles to silence
        enabled: When False, the consoles are left untouched
    """
    if not enabled:
        yield
        return
    previous = [c.quiet for c in consoles]
    for c in consoles:
        c.quiet = True
    try:
        yield
    finally:
        for c, was_quiet in zip(consoles, previous, strict=True):
            c.quiet = was_quiet


def strip_ansi_codes(text: str) -> str:
    """Remove ANSI escape sequences from text.

    Args:
        text: Text potentially containing ANSI codes

    Returns:
        Text with ANSI codes removed
    """
    ansi_escape = re.compile(r"\x1b\[[0-9;]*m")
    return ansi_escape.sub("", text)


class ValidationErrorCollector:
    """Collects validation errors and info messages during package validation."""

    def __init__(self) -> None:
        """Initialize the error collector."""
        self.errors: list[str] = []
        self.info: list[str] = []

    def add(self, message: str) -> None:
        """Add a single error message."""
        self.errors.append(message)

    def add_info(self, message: str) -> None:
        """Add a single info message."""
        self.info.append(message)

    def extend(self, messages: list[str]) -> None:
        """Add multiple error messages."""
        self.errors.extend(messages)

    @property
    def has_errors(self) -> bool:
        """Check if any errors have been collected."""
        return bool(self.errors)

    @property
    def has_info(self) -> bool:
        """Check if any info messages have been collected."""
        return bool(self.info)

    def format_errors(self) -> str:
        """Format errors as a bulleted list."""
        return "\n".join(f"[red]✗[/red] {error}" for error in self.errors)

    def format_info(self) -> str:
        """Format info messages as a bulleted list."""
        return "\n".join(f"[yellow]i[/yellow] {msg}" for msg in self.info)

    def __str__(self) -> str:
        """Format errors as a bulleted list."""
        return self.format_errors()


def load_yaml_file(
    path: Path, collector: ValidationErrorCollector
) -> dict[str, Any] | None:
    """Load and parse a YAML file, collecting any errors.

    Returns a dict if successful, None otherwise.
    Validates that the YAML contains a mapping (dict) at the top level.
    """
    if not path.is_file():
        collector.add(f"Missing YAML file: {path}")
        return None

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        collector.add(f"Invalid YAML syntax in {path}: {exc}")
        return None

    if data is None:
        collector.add(f"YAML file is empty: {path}")
        return None

    if not isinstance(data, dict):
        collector.add(
            f"{path} must contain a YAML mapping at the top level, got {type(data).__name__}"
        )
        return None

    return data


def validate_output_format(
    output_format: str | None,
    allow_txt: bool = False,
    allow_yaml: bool = False,
    allow_csv: bool = True,
    allow_table: bool = False,
) -> None:
    """Validate the output format parameter.

    Args:
        output_format: The output format to validate
        allow_txt: Whether to allow 'txt' format (for requirements files)
        allow_yaml: Whether to allow 'yaml' format
        allow_csv: Whether to allow 'csv' format (default: True)
        allow_table: Whether to allow 'table' format (for human-readable tables)

    Raises:
        typer.Exit: If the format is invalid
    """
    valid_formats = ["json"]
    if allow_csv:
        valid_formats.append("csv")
    if allow_txt:
        valid_formats.append("txt")
    if allow_yaml:
        valid_formats.append("yaml")
    if allow_table:
        valid_formats.append("table")

    if output_format is not None and output_format not in valid_formats:
        formats_str = "', '".join(valid_formats)
        console.print(
            f"[red]Error:[/red] Invalid output format '{output_format}'. "
            f"Must be '{formats_str}'."
        )
        raise typer.Exit(code=1)


def output_data(
    data: list[dict[str, Any]],
    headers: list[str],
    output_format: str | None,
    output_file: Path | None,
    table_title: str,
) -> None:
    """Output data in the specified format.

    Args:
        data: List of dictionaries containing the data rows
        headers: List of column headers
        output_format: Output format ('csv', 'json', 'yaml', or None for table)
        output_file: Optional file path to write output to
        table_title: Title for the table output
    """
    if output_format == "json":
        json_output = json.dumps(data, indent=2)
        if output_file:
            output_file.write_text(json_output)
            console.print(f"[green]Output written to {output_file}[/green]")
        else:
            console.print(json_output)
    elif output_format == "yaml":
        yaml_output = yaml.dump(data, default_flow_style=False, sort_keys=False)
        if output_file:
            output_file.write_text(yaml_output)
            console.print(f"[green]Output written to {output_file}[/green]")
        else:
            console.print(yaml_output)
    elif output_format == "csv":
        # Write CSV to string first
        csv_buffer = io.StringIO()
        writer = csv.DictWriter(csv_buffer, fieldnames=headers)
        writer.writeheader()
        writer.writerows(data)
        csv_output = csv_buffer.getvalue()

        if output_file:
            output_file.write_text(csv_output)
            console.print(f"[green]Output written to {output_file}[/green]")
        else:
            console.print(csv_output)
    else:
        # Default table output
        if output_file:
            console.print(
                "[yellow]Warning: --output-file is ignored for table output[/yellow]"
            )

        console.print(f"\n[bold]{table_title}[/bold]\n")
        table = Table(show_header=True, header_style="bold cyan")

        # Add columns with appropriate styling
        for header in headers:
            if "package" in header.lower() and "nexus" in header.lower():
                table.add_column(header, style="cyan", overflow="fold")
            elif "package" in header.lower():
                table.add_column(header, style="yellow", overflow="fold")
            elif "experiment" in header.lower():
                table.add_column(header, style="white", overflow="fold")
            else:
                table.add_column(header, overflow="fold")

        # Add rows
        for row in data:
            table.add_row(*[str(row[h]) for h in headers])

        console.print(table)


class PackageLoadError(Exception):
    """Raised by try_load_package_config when nexus.yaml exists but fails to load or validate."""


def try_load_package_config(
    package_dir: Path,
) -> AlgorithmNexusPackageConfig | None:
    """Attempt to load and validate a package configuration.

    Args:
        package_dir: Directory containing the nexus.yaml file

    Returns:
        - Validated AlgorithmNexusPackageConfig on success
        - None if nexus.yaml does not exist (directory is not a package)

    Raises:
        PackageLoadError: if nexus.yaml exists but fails to load or validate
          (a warning has already been printed to stderr)
    """
    error_console = Console(stderr=True)
    nexus_yaml_path = package_dir / "nexus.yaml"
    if not nexus_yaml_path.exists():
        return None

    collector = ValidationErrorCollector()
    nexus_data = load_yaml_file(nexus_yaml_path, collector)
    if nexus_data is None or collector.has_errors:
        error_console.print(
            f"[yellow]Warning:[/yellow] Skipping {package_dir.name}: "
            f"Failed to load nexus.yaml"
        )
        raise PackageLoadError(package_dir.name)

    try:
        return AlgorithmNexusPackageConfig.model_validate(nexus_data)
    except Exception as e:  # noqa: S112
        error_console.print(
            f"[yellow]Warning:[/yellow] Skipping {package_dir.name}: "
            f"Invalid package configuration ({type(e).__name__})"
        )
        raise PackageLoadError(package_dir.name) from e


def format_results(results: dict[str, Any], fmt: str) -> str:
    """Format benchmark results as JSON or YAML string.

    Args:
        results: Dictionary containing results to format
        fmt: Output format ('json' or 'yaml')

    Returns:
        Formatted string representation of results
    """
    if fmt == "json":
        return json.dumps(results, indent=2)
    else:  # yaml
        return yaml.safe_dump(results, default_flow_style=False, sort_keys=False)


def get_status_color(status: str) -> str:
    """Get the color name for a given status.

    Args:
        status: Status string (e.g., 'success', 'failed', 'started')

    Returns:
        Color name for Rich console formatting
    """
    status_colors = {
        "success": "green",
        "started": "cyan",
        "failed": "red",
    }
    return status_colors.get(status, "yellow")


def determine_output_format(
    output_format: str | None,
    output_file: Path | None,
    default: str = "table",
) -> str:
    """Determine the effective output format from CLI options.

    Precedence: explicit --output-format > file extension > default.

    Args:
        output_format: Explicitly requested format, or None.
        output_file: Output file path (used to infer format from extension), or None.
        default: Fallback format when neither of the above apply.

    Returns:
        Resolved format string (e.g. 'json', 'yaml', 'table').
    """
    if output_format:
        return output_format
    if output_file and output_file.suffix in (".yaml", ".yml"):
        return "yaml"
    if output_file:
        return "json"
    return default


def write_results_to_file(results: dict[str, Any], output_file: Path, fmt: str) -> None:
    """Write benchmark results to a file in the specified format.

    Args:
        results: Dictionary containing results to write
        output_file: Path to the output file
        fmt: Output format ('json' or 'yaml')
    """
    output_file.write_text(format_results(results, fmt))
    console.print(f"\nResults written to: {output_file}")


def print_structured_results(results: dict[str, Any], fmt: str) -> None:
    """Print benchmark results in structured format (JSON or YAML).

    Args:
        results: Dictionary containing results to print
        fmt: Output format ('json' or 'yaml')
    """
    # Write the raw text: Rich would wrap long lines and apply highlighting,
    # producing output that is no longer valid JSON/YAML when piped.
    text = format_results(results, fmt)
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    sys.stdout.flush()


def print_results_table(
    rows: list[dict[str, Any]],
    title: str,
    details_column: str,
) -> None:
    """Print a results table with Instance, Status, and a details column.

    Each row dict may contain:
      - ``submission_path`` (str): shown in the Submission column.
      - ``status`` (str): coloured in the Status column.
      - ``details`` (str): pre-formatted text for the details column.

    Args:
        rows: List of row dicts as described above.
        title: Table title.
        details_column: Header label for the third column.
    """
    table = Table(title=f"\n{title}", show_header=True)
    table.add_column("Instance", style="cyan", overflow="fold")
    table.add_column("Status", style="bold")
    table.add_column(details_column, overflow="fold")

    for row in rows:
        status = row.get("status", "unknown")
        color = get_status_color(status)
        status_display = f"[{color}]{status}[/{color}]"
        table.add_row(
            row.get("submission_path", "Unknown"),
            status_display,
            row.get("details", "-"),
        )

    console.print(table)


def print_human_readable_results(results: dict[str, Any]) -> None:
    """Print benchmark execution results as a table.

    Args:
        results: Dictionary containing results with 'instances' key
    """
    instances = results.get("instances")
    if not instances:
        console.print("[yellow]No benchmark submissions found[/yellow]")
        return

    rows = []
    for instance in instances:
        details = []
        if instance.get("message"):
            details.append(instance["message"])
        if instance.get("space_id"):
            details.append(f"Space ID: {instance['space_id']}")
        if instance.get("operation_id"):
            details.append(f"Operation ID: {instance['operation_id']}")
        if instance.get("ray_job_id"):
            details.append(f"Ray Job ID: {instance['ray_job_id']}")
        rows.append(
            {
                "submission_path": instance.get("submission_path", "Unknown"),
                "status": instance.get("status", "unknown"),
                "details": "\n".join(details) if details else "-",
            }
        )

    print_results_table(rows, title="Execution Results", details_column="Details")


# Made with Bob

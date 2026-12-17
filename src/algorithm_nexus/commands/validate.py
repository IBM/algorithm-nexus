# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0

"""Validate command for Algorithm Nexus CLI."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

try:
    import typer
    from pydantic import ValidationError
    from rich.console import Console
    from rich.panel import Panel
except ImportError:
    print(
        "Error: CLI dependencies are not installed.\n"
        "Please install them with: pip install algorithm-nexus[cli]",
        file=sys.stderr,
    )
    sys.exit(1)

from algorithm_nexus.commands.utils import (
    ValidationErrorCollector,
    determine_output_format,
    load_yaml_file,
    print_results_table,
    print_structured_results,
    quiet_consoles,
    validate_output_format,
    write_results_to_file,
)
from algorithm_nexus.models import (
    AlgorithmNexusModelConfig,
    AlgorithmNexusPackageConfig,
    BenchmarkInstance,
    CategoricalValueMapping,
    ExperimentConfig,
    FieldMapping,
    InstanceBinding,
    LogicalBenchmarkDefinition,
    extra_allowed_git_hosts,
)

if TYPE_CHECKING:
    from algorithm_nexus.commands.venv_manager import InstalledExperiment

console = Console()
err_console = Console(stderr=True)


def format_pydantic_error(error: dict[str, Any], file_path: Path) -> str:
    """Format a Pydantic validation error into a readable message."""
    loc = ".".join(str(x) for x in error["loc"])
    msg = error["msg"]

    # Extract more context from the error if available
    error_type = error.get("type", "")

    # For value_error types, the message usually contains the full explanation
    if error_type.startswith("value_error"):
        # The message already contains the full context
        return f"[bold]{file_path}[/bold]\n  Field: [cyan]{loc}[/cyan]\n  Error: {msg}"

    # For missing field errors
    if error_type == "missing":
        return f"[bold]{file_path}[/bold]\n  Field: [cyan]{loc}[/cyan]\n  Error: This required field is missing"

    # Default format for other errors
    return f"[bold]{file_path}[/bold]\n  Field: [cyan]{loc}[/cyan]\n  Error: {msg}"


def validate_nexus_yaml(
    package_dir: Path,
    collector: ValidationErrorCollector,
) -> AlgorithmNexusPackageConfig | None:
    """Validate nexus.yaml.

    Returns the validated package config if successful, None otherwise.
    """
    nexus_yaml_path = package_dir / "nexus.yaml"
    data = load_yaml_file(nexus_yaml_path, collector)
    if data is None:
        return None

    try:
        return AlgorithmNexusPackageConfig.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            collector.add(format_pydantic_error(error, nexus_yaml_path))
        return None


def validate_model_yaml(
    model_dir: Path, collector: ValidationErrorCollector
) -> AlgorithmNexusModelConfig | None:
    """Validate a model's model.yaml file.

    Returns the validated model config if successful, None otherwise.
    """
    model_yaml_path = model_dir / "model.yaml"
    data = load_yaml_file(model_yaml_path, collector)
    if data is None:
        return None

    try:
        return AlgorithmNexusModelConfig.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            collector.add(format_pydantic_error(error, model_yaml_path))
        return None


def validate_benchmark_submissions(
    model_dir: Path,
    collector: ValidationErrorCollector,
) -> None:
    """Validate a model's benchmark_submissions/ folder.

    Validates that each benchmark instance has a space.yaml file.
    Does not validate the contents of space.yaml as that is ADO's responsibility.
    """
    benchmark_submissions_dir = model_dir / "benchmark_submissions"

    # benchmark_submissions/ is optional
    if not benchmark_submissions_dir.exists():
        return

    if not benchmark_submissions_dir.is_dir():
        collector.add(
            f"benchmark_submissions must be a directory when present: {benchmark_submissions_dir}"
        )
        return

    # Validate each benchmark instance folder
    for instance_dir in benchmark_submissions_dir.iterdir():
        if not instance_dir.is_dir():
            continue

        space_yaml_path = instance_dir / "space.yaml"

        # Each benchmark instance must have a space.yaml
        if not space_yaml_path.exists():
            collector.add(
                f"[bold]{instance_dir}[/bold]\n"
                f"  Error: Missing required space.yaml file for benchmark instance '{instance_dir.name}'"
            )


def validate_optional_file(
    path: Path, collector: ValidationErrorCollector, context: str
) -> bool:
    """Validate optional file and add info if missing. Returns True if valid or doesn't exist."""
    if not path.exists():
        collector.add_info(f"{context}")
        return False
    elif not path.is_file():
        collector.add(f"{context} must be a file when present: {path}")
        return False

    return True


def validate_optional_dir(
    path: Path, collector: ValidationErrorCollector, context: str
) -> bool:
    """Validate optional directory and add info if missing. Returns True if valid or doesn't exist."""
    if not path.exists():
        collector.add_info(f"{context}")
        return False
    elif not path.is_dir():
        collector.add(f"{context} must be a directory when present: {path}")
        return False

    return True


def validate_model_directory(
    model_dir: Path,
    collector: ValidationErrorCollector,
) -> AlgorithmNexusModelConfig | None:
    """Validate a single model directory structure and contents.

    Returns the validated model config if successful, None otherwise.
    """
    if not model_dir.is_dir():
        collector.add(f"Model path is not a directory: {model_dir}")
        return None

    # Validate optional usage.md
    usage_md = model_dir / "usage.md"
    validate_optional_file(
        usage_md,
        collector,
        f"Optional model file missing for '{model_dir.name}': usage.md",
    )

    # Validate model.yaml
    model_config = validate_model_yaml(model_dir, collector)

    # Validate optional benchmark_submissions/
    validate_benchmark_submissions(model_dir, collector)

    return model_config


def validate_experiment_yaml(
    experiment_dir: Path,
    collector: ValidationErrorCollector,
) -> ExperimentConfig | None:
    """Validate an experiment's experiment_package.yaml file.

    Returns the validated experiment config if successful, None otherwise.
    """
    experiment_yaml_path = experiment_dir / "experiment_package.yaml"
    data = load_yaml_file(experiment_yaml_path, collector)
    if data is None:
        return None

    try:
        return ExperimentConfig.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            collector.add(format_pydantic_error(error, experiment_yaml_path))
        return None


def validate_package_directory(
    package_dir: Path, collector: ValidationErrorCollector
) -> None:
    """Validate the structure and contents of a Nexus package directory."""
    if not package_dir.is_dir():
        collector.add(f"Package path is not a directory: {package_dir}")
        return

    # Validate nexus.yaml
    validate_nexus_yaml(package_dir, collector)

    # Validate optional skills directory
    skills_dir = package_dir / "skills"
    validate_optional_dir(
        skills_dir, collector, "Optional package directory missing: skills"
    )

    # Check if models directory exists
    models_dir = package_dir / "models"
    if not validate_optional_dir(
        models_dir, collector, "Optional package directory missing: models"
    ):
        return

    # Track HuggingFace model IDs to detect duplicates
    hf_id_to_models: dict[str, list[str]] = {}

    # Only validate model directories if models_dir exists
    for model_dir in models_dir.iterdir():
        model_config = validate_model_directory(model_dir, collector)

        # Extract HF ID from validated model config for duplicate checking
        if model_config is not None:
            hf_id = model_config.model.id
            if hf_id not in hf_id_to_models:
                hf_id_to_models[hf_id] = []
            hf_id_to_models[hf_id].append(model_dir.name)

    # Check for duplicate HuggingFace model IDs
    for hf_id, model_names in hf_id_to_models.items():
        if len(model_names) > 1:
            models_list = ", ".join(f"'{name}'" for name in sorted(model_names))
            collector.add(
                f"Duplicate HuggingFace model ID '{hf_id}' found in models: {models_list}"
            )


def validate_package(
    package_path: Annotated[
        Path,
        typer.Argument(
            help="Path to a Nexus package directory.",
            dir_okay=True,
            file_okay=False,
            readable=True,
            resolve_path=True,
        ),
    ],
) -> None:
    """Validate Nexus package structure and YAML configuration files."""
    collector = ValidationErrorCollector()
    validate_package_directory(package_path, collector)

    if collector.has_errors:
        console.print(
            Panel(
                collector.format_errors(),
                title="[bold red]Validation Failed[/bold red]",
                border_style="red",
            )
        )
        raise typer.Exit(code=1)

    # Build success message
    success_message = "[green]✓[/green] All validation checks passed"

    if collector.has_info:
        success_message += (
            "\n\n[bold]Optional files/directories:[/bold]\n" + collector.format_info()
        )

    console.print(
        Panel(
            success_message,
            title="[bold green]Validation Successful[/bold green]",
            border_style="green",
        )
    )


def _print_validation_table(all_results: list[dict[str, Any]]) -> None:
    rows = []
    for result in all_results:
        issues = []
        if result.get("errors"):
            issues.extend([f"E: {e}" for e in result["errors"]])
        if result.get("warnings"):
            issues.extend([f"W: {w}" for w in result["warnings"]])
        rows.append(
            {
                "submission_path": result["submission_path"],
                "status": result["status"],
                "details": "\n".join(issues) if issues else "-",
            }
        )
    print_results_table(rows, title="Validation Results", details_column="Issues")


def _run_experiment_validation(
    *,
    pr_url: str | None,
    experiments_root: Path,
    experiment: str | None,
    benchmarks_root: Path,
    verbose: bool,
    fail_fast: bool,
) -> tuple[list[dict[str, Any]], int]:
    """Run the ADO/package validation and the binding checks.

    Returns:
        The combined list of result dicts and the number of failed items.
    """
    from algorithm_nexus.commands.benchmark_manager import BenchmarkManager

    # Create BenchmarkManager based on mode
    if pr_url:
        # PR mode
        manager = BenchmarkManager(pr_url=pr_url, execute=False)
        results = manager.validate(
            experiments_root=None,
            experiment_filter=None,
            verbose=verbose,
            fail_fast=fail_fast,
        )
    else:
        # All or experiment mode
        manager = BenchmarkManager(pr_url=None, execute=False)
        results = manager.validate(
            experiments_root=experiments_root,
            experiment_filter=experiment,
            verbose=verbose,
            fail_fast=fail_fast,
        )

    # Extract results
    all_results = list(results.instances)
    total_failed = results.failed

    # Bindings are checked against the benchmarks without a venv; the
    # ado-dependent metric checks reuse the catalogs Phase 1 collected
    # from each experiment package's venv
    if not pr_url and experiments_root.is_dir() and benchmarks_root.is_dir():
        for binding_result in validate_bindings(
            experiments_root,
            benchmarks_root,
            experiment,
            experiment_catalogs=manager.experiment_catalogs,
        ):
            if binding_result["status"] == "failed":
                total_failed += 1
            all_results.append(binding_result)

    return all_results, total_failed


def validate_experiments(
    pr_url: Annotated[
        str | None,
        typer.Option(
            "--pr",
            help="GitHub Pull Request URL (e.g., https://github.com/IBM/algorithm-nexus/pull/123). "
            "If not provided, validates all benchmark instances.",
        ),
    ] = None,
    allow_git_host: Annotated[
        list[str] | None,
        typer.Option(
            "--allow-git-host",
            help="Additional hostname to trust for VCS requirement specifiers "
            "(e.g. a GitHub Enterprise host). Repeat the flag to allow several "
            "hosts. Extends the built-in allowlist: github.com, www.github.com, "
            "github.ibm.com.",
        ),
    ] = None,
    experiments_root: Annotated[
        Path,
        typer.Option(
            "--experiments-root",
            help="Path to experiments directory",
        ),
    ] = Path("./experiments"),
    experiment: Annotated[
        str | None,
        typer.Option(
            "--experiment",
            help="Validate only benchmark submissions from a specific experiment",
        ),
    ] = None,
    benchmarks_root: Annotated[
        Path,
        typer.Option(
            "--benchmarks-root",
            help="Path to the logical benchmarks directory that experiment bindings "
            "are validated against (not used in --pr mode)",
        ),
    ] = Path("./benchmarks"),
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            help="Show detailed validation progress and logs. Without it, only the "
            "results (table, JSON or YAML) are printed.",
        ),
    ] = False,
    fail_fast: Annotated[
        bool,
        typer.Option(
            "--fail-fast",
            help="Stop validation on first error",
        ),
    ] = False,
    output_format: Annotated[
        Literal["json", "yaml", "table"] | None,
        typer.Option(
            "-o",
            "--output-format",
            help="Output format: 'json', 'yaml', or 'table' (default: table)",
        ),
    ] = None,
) -> None:
    """Validate experiments and their benchmark submissions.

    This command supports three modes:
    1. PR mode: Validate instances modified in a PR (provide pr_url)
    2. All mode: Validate all experiments and their submissions (no pr_url)
    3. Experiment mode: Validate submissions from a specific experiment (use --experiment)

    The command:
    - Checks that each experiment folder has a valid experiment_package.yaml
    - Installs the experiment package(s) in an isolated virtual environment and
      checks that the declared experiments are available
    - Validates each submission with ADO dry-run
    - Validates the bindings in experiments/<name>/bindings against the logical
      benchmarks (schema, instance/experiment references, metric, property and
      artifact mappings); not done in PR mode
    - Reports validation results
    """
    from algorithm_nexus.commands import ado_validator, benchmark_manager, venv_manager

    # Validate output format if specified
    if output_format:
        validate_output_format(
            output_format, allow_yaml=True, allow_csv=False, allow_table=True
        )

    # Warn if both experiment filter and PR URL are provided (experiment is ignored in PR mode)
    if experiment and pr_url:
        err_console.print(
            "[yellow]Warning:[/yellow] --experiment is ignored when --pr is specified. "
            "In PR mode, only instances changed in the PR are validated."
        )

    # Validate experiment exists if experiment filter is specified (non-PR mode only)
    if experiment and not pr_url:
        experiment_path = experiments_root / experiment
        if not experiment_path.is_dir():
            err_console.print(
                f"[red]Error:[/red] Experiment '{experiment}' not found in {experiments_root.resolve()}"
            )
            err_console.print(
                "\nTo see available experiments, run: [cyan]nexus list experiments[/cyan]"
            )
            raise typer.Exit(code=1)

    # Progress/log output is only shown with --verbose; otherwise the only output
    # is the final result (table, JSON or YAML). Errors still go to stderr.
    progress_consoles = (
        benchmark_manager.console,
        venv_manager.console,
        ado_validator.console,
    )

    try:
        # Scoped to this validation run; the override is never read from the
        # repository, so a pull request cannot widen its own allowlist.
        with (
            extra_allowed_git_hosts(allow_git_host or []),
            quiet_consoles(*progress_consoles, enabled=not verbose),
        ):
            all_results, total_failed = _run_experiment_validation(
                pr_url=pr_url,
                experiments_root=experiments_root,
                experiment=experiment,
                benchmarks_root=benchmarks_root,
                verbose=verbose,
                fail_fast=fail_fast,
            )

        # Determine output format (default to table for human-readable)
        fmt = output_format or "table"

        # Format output based on requested format
        if fmt in ("json", "yaml"):
            # Structured output (JSON or YAML)
            output_data = {
                "pr_url": pr_url,
                "instances": all_results,
            }
            print_structured_results(output_data, fmt)
        else:
            # Human-readable table output (default)
            _print_validation_table(all_results)

        # Exit with error if any validation failed
        if total_failed > 0:
            raise typer.Exit(code=1)

    except KeyboardInterrupt:
        err_console.print("\n[yellow]Interrupted by user[/yellow]")
        raise typer.Exit(code=130)
    except typer.Exit:
        # Re-raise typer.Exit to preserve exit codes
        raise
    except Exception as e:
        err_console.print(f"\n[red]Error:[/red] {e}")
        if verbose:
            import traceback

            err_console.print(traceback.format_exc())
        raise typer.Exit(code=1)


def _check_binding_integrity(
    binding: InstanceBinding,
    property_ids: set[str],
    metric_ids: set[str] | None,
    collector: ValidationErrorCollector,
    file_path: Path,
    binding_index: int,
    instance: BenchmarkInstance | None = None,
    instance_root: Path | None = None,
) -> None:
    """Check referential integrity between a binding and its parent definition.

    When ``instance`` and ``instance_root`` are given, ``instanceArtifactMapping`` is
    also checked against the instance's declared artifacts and the files on disk.
    """
    prefix = f"[bold]{file_path}[/bold]\n  Binding[{binding_index}]"

    # 1. Metric identifiers in metricMapping must exist in the definition
    if binding.metricMapping and metric_ids is not None:
        for entry in binding.metricMapping:
            mid = entry.benchmark.identifier
            if mid not in metric_ids:
                collector.add(
                    f"{prefix}: metricMapping references unknown benchmark metric '{mid}'"
                )

    # 2. Property identifiers in problemPropertyMapping must exist in the definition
    mapped_instance_properties: set[str] = set()
    if binding.problemPropertyMapping:
        for pm_entry in binding.problemPropertyMapping:
            if isinstance(pm_entry, FieldMapping):
                pid = pm_entry.instance.identifier
                mapped_instance_properties.add(pid)
                if pid not in property_ids:
                    collector.add(
                        f"{prefix}: problemPropertyMapping references unknown benchmark property '{pid}'"
                    )
            elif isinstance(pm_entry, CategoricalValueMapping):
                pid = pm_entry.categoricalValue.property.identifier
                mapped_instance_properties.add(pid)
                if pid not in property_ids:
                    collector.add(
                        f"{prefix}: problemPropertyMapping references unknown benchmark property '{pid}'"
                    )

    # 3. instanceArtifactMapping must reference declared artifacts and existing files
    if binding.instanceArtifactMapping and instance is not None:
        artifact_locations = {
            a.property.identifier: a.artifactsLocation
            for a in instance.instanceArtifacts or []
        }
        for am_entry in binding.instanceArtifactMapping:
            aid = am_entry.instance.identifier
            if aid not in artifact_locations:
                collector.add(
                    f"{prefix}: instanceArtifactMapping references unknown instance artifact '{aid}'"
                )
                continue
            if instance_root is None:
                continue
            location = artifact_locations[aid]
            for fname in am_entry.validValues:
                if not (instance_root / location / fname).is_file():
                    collector.add(
                        f"{prefix}: instanceArtifactMapping validValues file '{fname}' for artifact '{aid}' does not exist in '{location}'"
                    )


def _index_benchmarks(
    benchmarks_root: Path,
) -> dict[str, tuple[Path, LogicalBenchmarkDefinition]]:
    """Map benchmarkIdentifier to (benchmark path, parsed definition), skipping invalid ones."""
    index: dict[str, tuple[Path, LogicalBenchmarkDefinition]] = {}
    for item in sorted(benchmarks_root.iterdir()):
        if item.name.startswith("."):
            continue
        if item.is_dir():
            definition_file = item / "benchmark.yaml"
        elif item.suffix in (".yaml", ".yml"):
            definition_file = item
        else:
            continue
        if not definition_file.is_file():
            continue
        data = load_yaml_file(definition_file, ValidationErrorCollector())
        if data is None:
            continue
        try:
            definition = LogicalBenchmarkDefinition.model_validate(data)
        except ValidationError:
            continue
        index[definition.benchmarkIdentifier] = (item, definition)
    return index


def _find_instance(
    benchmark_path: Path, instance_id: str
) -> tuple[BenchmarkInstance, Path] | None:
    """Find an instance by instanceIdentifier; returns it with its root folder."""
    instances_dir = benchmark_path / "instances"
    if not instances_dir.is_dir():
        return None
    for item in sorted(instances_dir.iterdir()):
        if item.name.startswith("."):
            continue
        if not (item.is_dir() or item.suffix in (".yaml", ".yml")):
            continue
        # Instance errors are reported by the benchmark validation, not here
        instance = validate_instance(item, set(), ValidationErrorCollector(), None)
        if instance is not None and instance.instanceIdentifier == instance_id:
            return instance, item if item.is_dir() else item.parent
    return None


def validate_bindings(
    experiments_root: Path,
    benchmarks_root: Path,
    experiment_filter: str | None = None,
    experiment_catalogs: dict[str, dict[int, list[InstalledExperiment] | None]]
    | None = None,
) -> list[dict[str, Any]]:
    """Validate every experiments/<name>/bindings/*.yaml against the benchmarks.

    Checks schema, that the referenced benchmark and instance exist, that the
    experiment is declared in the experiment package, that metric/property/artifact
    mappings match the benchmark and instance, and that binding identifiers are unique.

    When ``experiment_catalogs`` is given (experiment directory name -> package
    index -> experiments installed by that package, see
    ``BenchmarkManager.experiment_catalogs``), the binding's metrics are also
    checked against the target properties of the bound experiment.
    """
    benchmarks = _index_benchmarks(benchmarks_root)
    seen_ids: dict[str, Path] = {}
    results: list[dict[str, Any]] = []

    for exp_dir in sorted(experiments_root.iterdir()):
        bindings_dir = exp_dir / "bindings"
        if exp_dir.name.startswith(".") or not bindings_dir.is_dir():
            continue
        if experiment_filter and exp_dir.name != experiment_filter:
            continue

        exp_config: ExperimentConfig | None = None
        if (exp_dir / "experiment_package.yaml").is_file():
            exp_config = validate_experiment_yaml(exp_dir, ValidationErrorCollector())

        exp_catalogs = (
            None
            if experiment_catalogs is None
            else experiment_catalogs.get(exp_dir.name, {})
        )

        for binding_file in sorted(bindings_dir.iterdir()):
            if (
                not binding_file.is_file()
                or binding_file.name.startswith(".")
                or binding_file.suffix not in (".yaml", ".yml")
            ):
                continue
            collector = ValidationErrorCollector()
            _validate_binding_file(
                binding_file,
                benchmarks,
                exp_config,
                seen_ids,
                collector,
                exp_catalogs,
            )
            results.append(
                {
                    "submission_path": str(binding_file),
                    "status": "failed" if collector.has_errors else "success",
                    "errors": collector.errors,
                    "warnings": collector.info,
                }
            )
    return results


def _validate_binding_file(
    binding_file: Path,
    benchmarks: dict[str, tuple[Path, LogicalBenchmarkDefinition]],
    exp_config: ExperimentConfig | None,
    seen_ids: dict[str, Path],
    collector: ValidationErrorCollector,
    catalogs: dict[int, list[InstalledExperiment] | None] | None = None,
) -> None:
    data = load_yaml_file(binding_file, collector)
    if data is None:
        return
    try:
        binding = InstanceBinding.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            collector.add(format_pydantic_error(error, binding_file))
        return

    bid = binding.instanceBindingIdentifier
    if bid in seen_ids:
        collector.add(
            f"{binding_file}: instanceBindingIdentifier '{bid}' is already used by {seen_ids[bid]}"
        )
    else:
        seen_ids[bid] = binding_file

    exp_id = binding.experiment.experimentIdentifier
    if exp_config is not None and exp_id not in exp_config.experiment_ids:
        collector.add(
            f"{binding_file}: experiment '{exp_id}' is not listed in experiment_package.yaml"
        )

    benchmark_id, instance_id = binding.instanceReference.split("/")
    if benchmark_id not in benchmarks:
        collector.add(
            f"{binding_file}: instanceReference refers to unknown benchmark '{benchmark_id}'"
        )
        return
    benchmark_path, definition = benchmarks[benchmark_id]
    found = _find_instance(benchmark_path, instance_id)
    if found is None:
        collector.add(
            f"{binding_file}: instanceReference refers to unknown instance '{instance_id}' of benchmark '{benchmark_id}'"
        )
    instance, instance_root = found or (None, None)

    _check_binding_integrity(
        binding,
        {p.identifier for p in definition.problemProperties},
        {m.identifier for m in definition.metrics}
        if definition.metrics is not None
        else None,
        collector,
        binding_file,
        0,
        instance=instance,
        instance_root=instance_root,
    )

    if catalogs is not None:
        _check_binding_metrics(
            binding, definition, exp_config, catalogs, collector, binding_file
        )


def _check_binding_metrics(
    binding: InstanceBinding,
    definition: LogicalBenchmarkDefinition,
    exp_config: ExperimentConfig | None,
    catalogs: dict[int, list[InstalledExperiment] | None],
    collector: ValidationErrorCollector,
    binding_file: Path,
) -> None:
    """Check a binding's metrics against the bound experiment's target properties.

    Every ``metricMapping[].experiment`` must be a target property of the
    experiment (error). Every benchmark metric without a ``metricMapping`` entry
    is expected to be a target property with the same name (warning).
    """
    from algorithm_nexus.commands.benchmark_manager import select_package_index

    ref = binding.experiment
    label = f"{ref.actuatorIdentifier}.{ref.experimentIdentifier}"
    if exp_config is None:
        return
    pkg_idx, _ = select_package_index(
        [ref.model_dump(exclude_none=True)], exp_config.packages
    )
    if pkg_idx is None:
        # Not declared by any package: already reported as an error.
        return
    installed = catalogs.get(pkg_idx)
    if installed is None:
        collector.add_info(
            f"{binding_file}: Metrics not checked against experiment '{label}': its experiment "
            "package was not installed or failed verification"
        )
        return

    candidates = [
        e
        for e in installed
        if e.experimentIdentifier == ref.experimentIdentifier
        and e.actuatorIdentifier == ref.actuatorIdentifier
    ]
    if not candidates:
        collector.add(
            f"{binding_file}: Experiment '{label}' is not provided by its experiment package "
            f"(package {exp_config.packages[pkg_idx].requirement_specifier!r})"
        )
        return
    experiment = next(
        (e for e in candidates if e.version == ref.experimentVersion), candidates[0]
    )
    targets = set(experiment.targetProperties)

    mapped_benchmark_metrics: set[str] = set()
    for entry in binding.metricMapping or []:
        mapped_benchmark_metrics.add(entry.benchmark.identifier)
        if entry.experiment.identifier not in targets:
            collector.add(
                f"{binding_file}: metricMapping maps benchmark metric '{entry.benchmark.identifier}' "
                f"to '{entry.experiment.identifier}', which is not a target property "
                f"of experiment '{label}' (target properties: "
                f"{', '.join(sorted(targets)) or 'none'})"
            )

    for metric in definition.metrics or []:
        mid = metric.identifier
        if mid not in mapped_benchmark_metrics and mid not in targets:
            collector.add_info(
                f"{binding_file}: Benchmark metric '{mid}' has no metricMapping entry and experiment "
                f"'{label}' has no target property with that name"
            )


def validate_instance(
    instance_target: Path,
    problem_property_ids: set[str],
    collector: ValidationErrorCollector,
    parent_benchmark_identifier: str | None,
    problem_property_domains: dict[str, Any] | None = None,
) -> BenchmarkInstance | None:
    """Validate a benchmark instance (either an instance directory containing instance.yaml or a standalone instance YAML).

    Args:
        instance_target:
            Path to the instance directory or a standalone instance YAML file.
        problem_property_domains:
            Optional map of problem property identifier to its ``PropertyDomain``.
            When given, variant values must lie in the property's domain.
        problem_property_ids:
            Set of valid problem property identifiers from the parent benchmark.
        collector:
            Collects validation errors and informational messages.
        parent_benchmark_identifier:
            The ``benchmarkIdentifier`` of the parent benchmark.
            When ``None``, the cross-check between the instance's ``benchmarkIdentifier``
            and the parent benchmark is skipped.

    Returns:
        The parsed ``BenchmarkInstance`` if schema validation passes, ``None`` otherwise.
    """
    if instance_target.is_dir():
        instance_file = instance_target / "instance.yaml"
        if not instance_file.is_file():
            # Fall back to single yaml file in folder if instance.yaml not explicitly named
            cand_yamls = [
                p
                for p in instance_target.iterdir()
                if p.suffix in (".yaml", ".yml") and p.is_file()
            ]
            if len(cand_yamls) == 1:
                instance_file = cand_yamls[0]
            else:
                collector.add(
                    f"{instance_target}: missing required 'instance.yaml' file"
                )
                return None
    else:
        instance_file = instance_target

    data = load_yaml_file(instance_file, collector)
    if data is None:
        return None

    try:
        instance = BenchmarkInstance.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            collector.add(format_pydantic_error(error, instance_file))
        return None

    # Validate that the instance's benchmarkIdentifier matches the parent benchmark
    if (
        parent_benchmark_identifier
        and instance.benchmarkIdentifier != parent_benchmark_identifier
    ):
        collector.add(
            f"{instance_file}: benchmarkIdentifier '{instance.benchmarkIdentifier}' "
            f"does not match parent benchmark identifier '{parent_benchmark_identifier}'"
        )

    # Validate problemPropertyValues identifiers against the benchmark's problemProperties
    covered_ids: set[str] = set()
    if instance.problemPropertyValues:
        for pv in instance.problemPropertyValues:
            pid = pv.property.identifier
            if pid not in problem_property_ids:
                collector.add(
                    f"{instance_file}: problemPropertyValues references unknown problem property '{pid}'"
                )
            elif pid in covered_ids:
                collector.add(
                    f"{instance_file}: problemPropertyValues defines a duplicate value for problem property '{pid}'"
                )
            else:
                covered_ids.add(pid)

    # Properties without a top-level value must be given one in every variant
    variant_ids = problem_property_ids - covered_ids
    if instance.variants:
        seen_combinations: set[tuple[str, ...]] = set()
        for idx, variant in enumerate(instance.variants):
            vlabel = f"variants[{idx}]"
            vcovered: set[str] = set()
            for pv in variant.problemPropertyValues:
                pid = pv.property.identifier
                if pid not in problem_property_ids:
                    collector.add(
                        f"{instance_file}: {vlabel} references unknown problem property '{pid}'"
                    )
                elif pid in covered_ids:
                    collector.add(
                        f"{instance_file}: {vlabel} defines problem property '{pid}' which already has a value in problemPropertyValues"
                    )
                elif pid in vcovered:
                    collector.add(
                        f"{instance_file}: {vlabel} defines a duplicate value for problem property '{pid}'"
                    )
                else:
                    vcovered.add(pid)
                    domain = (problem_property_domains or {}).get(pid)
                    if domain is not None and not domain.valueInDomain(pv.value):
                        collector.add(
                            f"{instance_file}: {vlabel} value {pv.value!r} for problem property '{pid}' is outside the property's domain"
                        )
            for pid in sorted(variant_ids - vcovered):
                collector.add(
                    f"{instance_file}: {vlabel} is missing a value for problem property '{pid}'"
                )
            combination = tuple(
                f"{pv.property.identifier}={pv.value!r}"
                for pv in sorted(
                    variant.problemPropertyValues, key=lambda v: v.property.identifier
                )
            )
            if combination in seen_combinations:
                collector.add(
                    f"{instance_file}: {vlabel} duplicates the problem property values of another variant"
                )
            seen_combinations.add(combination)
    else:
        for pid in sorted(variant_ids):
            collector.add(
                f"{instance_file}: instance is missing a value for problem property '{pid}'"
            )

    # Validate instancePropertyValues (optional, free-form generative properties)
    if instance.instancePropertyValues:
        seen_instance_ids: set[str] = set()
        for ipv in instance.instancePropertyValues:
            iid = ipv.property.identifier
            if iid in problem_property_ids:
                collector.add(
                    f"{instance_file}: instancePropertyValues identifier '{iid}' conflicts with a problem property of the same name"
                )
            elif iid in seen_instance_ids:
                collector.add(
                    f"{instance_file}: instancePropertyValues defines a duplicate value for instance property '{iid}'"
                )
            else:
                seen_instance_ids.add(iid)

    # Validate instanceArtifacts — each artifactsLocation subfolder must exist
    if instance.instanceArtifacts:
        for artifact in instance.instanceArtifacts:
            folder_name = artifact.artifactsLocation
            folder_path = (
                instance_target / folder_name
                if instance_target.is_dir()
                else instance_target.parent / folder_name
            )
            if not folder_path.is_dir():
                prop_id = artifact.property.identifier
                collector.add(
                    f"{instance_file}: artifactsLocation folder '{folder_name}' for artifact '{prop_id}' does not exist in {instance_target if instance_target.is_dir() else instance_target.parent}"
                )

    # Validate variant artifact files against the declared artifact locations
    if instance.variants:
        instance_root = (
            instance_target if instance_target.is_dir() else instance_target.parent
        )
        artifact_locations = {
            a.property.identifier: a.artifactsLocation
            for a in instance.instanceArtifacts or []
        }
        # Artifacts that appear in any variant must appear in every variant
        varying_artifacts = {
            av.property.identifier
            for v in instance.variants
            for av in v.instanceArtifactValues or []
        }
        file_owners: dict[tuple[str, str], int] = {}
        for idx, variant in enumerate(instance.variants):
            variant_artifacts = {
                av.property.identifier for av in variant.instanceArtifactValues or []
            }
            for aid in sorted(varying_artifacts - variant_artifacts):
                collector.add(
                    f"{instance_file}: variants[{idx}] has no files for instance artifact '{aid}', which other variants define"
                )
            for av in variant.instanceArtifactValues or []:
                aid = av.property.identifier
                if aid not in artifact_locations:
                    collector.add(
                        f"{instance_file}: variants[{idx}] references undeclared instance artifact '{aid}'"
                    )
                    continue
                for fname in av.values:
                    owner = file_owners.setdefault((aid, fname), idx)
                    if owner != idx:
                        collector.add(
                            f"{instance_file}: file '{fname}' of artifact '{aid}' is listed in both variants[{owner}] and variants[{idx}]"
                        )
                    if not (instance_root / artifact_locations[aid] / fname).is_file():
                        collector.add(
                            f"{instance_file}: variants[{idx}] file '{fname}' for artifact '{aid}' does not exist in '{artifact_locations[aid]}'"
                        )

    return instance


def validate_logical_benchmark_file(
    file: Path,
    collector: ValidationErrorCollector,
    instance_ids: set[str] | None = None,
) -> LogicalBenchmarkDefinition | None:
    """Validate a logical benchmark YAML file against the schema and referential integrity rules.

    Returns the parsed LogicalBenchmarkDefinition if schema validation passes, None otherwise.
    Integrity errors are collected but do not prevent returning the parsed object.
    """
    data = load_yaml_file(file, collector)
    if data is None:
        return None

    try:
        parsed = LogicalBenchmarkDefinition.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            collector.add(format_pydantic_error(error, file))
        return None

    # Referential integrity checks
    metric_ids = (
        {m.identifier for m in parsed.metrics} if parsed.metrics is not None else None
    )

    # Ranking integrity: ranking.metric must exist in the defined metrics
    if (
        parsed.ranking is not None
        and metric_ids is not None
        and parsed.ranking.metric not in metric_ids
    ):
        collector.add(
            f"[bold]{file}[/bold]\n  ranking.metric '{parsed.ranking.metric}' "
            f"is not defined in metrics"
        )

    return parsed


_ALLOWED_FILE_NAMES: frozenset[str] = frozenset(
    {"benchmark.yaml", "README.md", "NOTICE", "instances"}
)


def validate_logical_benchmark_directory(
    benchmark_dir: Path,
    collector: ValidationErrorCollector,
) -> LogicalBenchmarkDefinition | None:
    """Validate a benchmark directory (benchmark.yaml, instances/, artifacts/)."""
    problem_file = benchmark_dir / "benchmark.yaml"
    if not problem_file.is_file():
        # Fall back to single-file named after folder or any yaml if benchmark.yaml not found
        candidate_yamls = list(benchmark_dir.glob("*.yaml"))
        if len(candidate_yamls) == 1:
            problem_file = candidate_yamls[0]
        else:
            collector.add(f"{benchmark_dir}: missing required 'benchmark.yaml' file")
            return None

    # Check instances/ presence unconditionally so the note always appears,
    # even when other errors are present.
    instances_dir = benchmark_dir / "instances"
    if not instances_dir.exists():
        collector.add_info(
            f"{benchmark_dir.name}: benchmark has no instances (instances/ folder not present)"
        )
    elif not instances_dir.is_dir():
        collector.add(f"{instances_dir}: 'instances' must be a directory")
    elif not any(p for p in instances_dir.iterdir() if not p.name.startswith(".")):
        collector.add_info(
            f"{benchmark_dir.name}: benchmark has no instances (instances/ folder is empty)"
        )

    # Reject any entries that are not benchmark.yaml, README.md, or instances/
    allowed_list = ", ".join(f"'{name}'" for name in sorted(_ALLOWED_FILE_NAMES))
    for entry in sorted(benchmark_dir.iterdir()):
        if entry.name.startswith("."):
            continue
        if entry.name not in _ALLOWED_FILE_NAMES:
            collector.add(
                f"{benchmark_dir}: unexpected entry '{entry.name}' — "
                f"a benchmark folder may only contain {allowed_list}"
            )

    if collector.has_errors:
        return None

    # First pass: parse benchmark.yaml data to get property IDs
    data = load_yaml_file(problem_file, collector)
    if data is None:
        return None

    try:
        config = LogicalBenchmarkDefinition.model_validate(data)
    except ValidationError as exc:
        for error in exc.errors():
            collector.add(format_pydantic_error(error, problem_file))
        return None

    problem_property_ids = {p.identifier for p in config.problemProperties}

    # Validate instances folder contents (already confirmed it exists and is a dir above)
    discovered_instance_ids: set[str] = set()
    if instances_dir.is_dir():
        visible_items = [
            item
            for item in sorted(instances_dir.iterdir())
            if not item.name.startswith(".")
        ]
        for item in visible_items:
            if item.is_dir() or (item.is_file() and item.suffix in (".yaml", ".yml")):
                inst = validate_instance(
                    item,
                    problem_property_ids,
                    collector,
                    config.benchmarkIdentifier,
                    problem_property_domains={
                        p.identifier: p.propertyDomain
                        for p in config.problemProperties
                        if p.propertyDomain is not None
                    },
                )
                if inst is not None:
                    discovered_instance_ids.add(inst.instanceIdentifier)

    # Validate logical benchmark file with collected instance_ids
    return validate_logical_benchmark_file(
        problem_file,
        collector,
        instance_ids=discovered_instance_ids or None,
    )


def validate_logical_benchmarks(
    benchmarks_root: Annotated[
        Path,
        typer.Option(
            "--benchmarks-root",
            help="Path to the directory containing logical benchmark folders or YAML files.",
            exists=True,
            file_okay=False,
            dir_okay=True,
            resolve_path=True,
        ),
    ] = Path("./benchmarks"),
    file: Annotated[
        Path | None,
        typer.Option(
            "--file",
            help="Validate a single logical benchmark YAML file or benchmark folder instead of the whole root directory.",
            exists=True,
            file_okay=True,
            dir_okay=True,
            readable=True,
            resolve_path=True,
        ),
    ] = None,
    output_format: Annotated[
        Literal["json", "yaml", "table"] | None,
        typer.Option(
            "-o",
            "--output-format",
            help="Output format: 'json', 'yaml', or 'table' (default: table)",
        ),
    ] = None,
    output_file: Annotated[
        Path | None,
        typer.Option(
            "--output-file",
            help="Write results to a file. Format is inferred from the file extension (.json/.yaml) unless --output-format is also set.",
            dir_okay=False,
            writable=True,
        ),
    ] = None,
) -> None:
    """Validate logical benchmark definitions and instances.

    This command supports two modes:
    1. Directory mode: validate all benchmark folders / *.yaml files under --benchmarks-root (default: ./benchmarks)
    2. Single target mode: validate one file or directory via --file

    Checks performed:
    - Schema correctness for benchmark.yaml (required fields, valid structure)
    - Referential integrity (binding identifiers match the definition, property/metric
      references exist in the definition)
    - Instance YAML validation (schema correctness, parameter validity, artifact existence)

    Exit code is 0 on success, 1 if any target fails validation.
    """
    # NOTE: no verbose mode — errors are always shown in the table's Issues column
    if output_format:
        validate_output_format(
            output_format, allow_yaml=True, allow_csv=False, allow_table=True
        )

    # Collect targets to validate (can be benchmark directories or YAML files)
    targets: list[Path] = []
    if file is not None:
        targets = [file]
    else:
        # Look for benchmark directories first (directories with benchmark.yaml or instances)
        for item in sorted(benchmarks_root.iterdir()):
            if (item.is_dir() and not item.name.startswith(".")) or (
                item.is_file() and item.suffix in (".yaml", ".yml")
            ):
                targets.append(item)

        if not targets:
            err_console.print(
                f"[yellow]No benchmarks found in {benchmarks_root.resolve()}[/yellow]"
            )
            raise typer.Exit(code=0)

    all_results: list[dict[str, Any]] = []
    total_failed = 0

    for target in targets:
        collector = ValidationErrorCollector()
        if target.is_dir():
            validate_logical_benchmark_directory(target, collector)
        else:
            validate_logical_benchmark_file(target, collector)

        success = not collector.has_errors
        if not success:
            total_failed += 1

        result: dict[str, Any] = {
            "submission_path": str(target),
            "status": "success" if success else "failed",
            "errors": collector.errors,
            "warnings": collector.info,
        }
        all_results.append(result)

    output_data = {"files": all_results}

    fmt = determine_output_format(output_format, output_file, default="table")

    if output_file:
        write_results_to_file(output_data, output_file, fmt)
    elif fmt in ("json", "yaml"):
        print_structured_results(output_data, fmt)
    else:
        _print_validation_table(all_results)

    if total_failed > 0:
        raise typer.Exit(code=1)

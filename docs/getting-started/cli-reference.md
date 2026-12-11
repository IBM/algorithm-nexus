# CLI Reference

The `nexus` command-line interface provides tools for managing and validating
Nexus packages.

## Global Options

The `nexus` CLI provides the following global behavior:

- **Help**: Use `--help` with any command to see detailed usage information
- **Exit Codes**: Commands exit with code `0` on success and `1` on failure

## Getting Help

### Command Help

Get help for any command:

```bash
nexus --help
nexus validate --help
nexus list --help
nexus run --help
```

### Version Information

Check the installed version:

```bash
nexus --version
```

## nexus validate

Validate various aspects of Nexus packages.

### Subcommands

#### nexus validate package

Validate the structure and configuration of a Nexus package directory.

**Usage:**

```bash
nexus validate package <package_path>
```

**Arguments:**

- `package_path` (required): Path to a Nexus package directory to validate

**Examples:**

Validate a package in the current directory:

```bash
nexus validate package .
```

Validate a package at a specific path:

```bash
nexus validate package packages/my-package
```

#### nexus validate experiments

Validate benchmark submissions in three modes: PR changes, all submissions, or
specific package.

Unless `--pr` is used, it also validates the bindings in
`experiments/<name>/bindings/*.yaml` against the logical benchmarks. Each binding
is checked for:

- schema correctness and a unique `instanceBindingIdentifier`
- an `experimentIdentifier` listed in the experiment's `experiment_package.yaml`
- an `instanceReference` that points to an existing benchmark and instance
- `metricMapping` and `problemPropertyMapping` entries that exist in the benchmark
- `instanceArtifactMapping` entries that name an artifact declared by the instance,
  with every `validValues` file present in that artifact's `artifactsLocation`

!!! warning
    This command installs the experiment packages it validates, which runs their
    build code. Validate untrusted repositories or pull requests only in a
    disposable sandbox or CI runner without credentials. See
    [Validation Considerations](../design/benchmarking/benchmark_experiments_and_submissions.md#4-validation-considerations).

**Usage:**

```bash
# Validate PR changes
nexus validate experiments --pr <pr_url> [OPTIONS]

# Validate all benchmark submissions
nexus validate experiments [OPTIONS]

# Validate specific experiment
nexus validate experiments --experiment <experiment_name> [OPTIONS]
```

**Options:**

- `--pr URL`: GitHub Pull Request URL (e.g.,
  `https://github.com/IBM/algorithm-nexus/pull/123`). If not provided, validates
  all benchmark submissions.
- `--experiments-root PATH`: Path to experiments directory (default: `./experiments`)
- `--benchmarks-root PATH`: Path to the logical benchmarks that bindings are
  validated against (default: `./benchmarks`). Not used with `--pr`
- `--experiment NAME`: Validate only benchmark submissions and bindings from a specific experiment
- `--verbose`: Show detailed validation output
- `--fail-fast`: Stop validation on first error
- `-o, --output-format [table|json|yaml]`: Output format (default: `table`)

**Examples:**

Validate benchmarks in a PR:

```bash
nexus validate experiments --pr https://github.com/IBM/algorithm-nexus/pull/123
```

Validate all benchmark submissions:

```bash
nexus validate experiments
```

Validate only submissions from a specific experiment:

```bash
nexus validate experiments --experiment sorting_algorithms
```

Validate with verbose output:

```bash
nexus validate experiments --pr https://github.com/IBM/algorithm-nexus/pull/123 --verbose
```

Validate and stop on first error:

```bash
nexus validate experiments --fail-fast
```

Get results in JSON format:

```bash
nexus validate experiments --output-format json
# or using the short form
nexus validate experiments -o json
```

Get results in YAML format:

```bash
nexus validate experiments --output-format yaml
# or using the short form
nexus validate experiments -o yaml
```

**How it works:**

1. **Discovery**: Finds benchmark submissions based on mode:
    - PR mode: Analyzes PR diff to find modified submissions
    - All mode: Scans packages directory for all submissions
    - Package mode: Finds submissions in specified package
2. **Dependency Resolution**: Groups submissions by required benchmark packages
3. **Isolation**: Creates temporary virtual environments for each dependency set.
   Each package listed in an `experiment_package.yaml` gets its own environment
4. **Installation**: Installs required benchmark packages using `uv` (10-100x
   faster) or `pip`. When `experiment_package.yaml` lists several packages, each
   is installed in its own separate environment and its experiments are
   verified
5. **Validation**: Validates each submission's `space.yaml` structure using
   Pydantic models and ADO dry-run. When an experiment is provided by several
   packages, a submission is validated in the environment of the package that
   declares the `experimentIdentifier` and `experimentVersion` it references
   (an exact version match is preferred, then the same major version)
6. **Reporting**: Displays results in table or JSON format with validation
   status, errors, and warnings

**Requirements:**

- For PR mode: GitHub CLI (`gh`) must be installed and authenticated
- ADO must be included as a dependency in benchmark packages

#### nexus validate logical-benchmarks

Validate logical benchmark YAML files for schema correctness and referential integrity.

Experiment bindings are validated by [`nexus validate experiments`](#nexus-validate-experiments).

**Usage:**

```bash
# Validate all files under ./benchmarks (default)
nexus validate logical-benchmarks [OPTIONS]

# Validate all files under a custom directory
nexus validate logical-benchmarks --benchmarks-root <path> [OPTIONS]

# Validate a single file
nexus validate logical-benchmarks --file <path> [OPTIONS]
```

**Options:**

- `--benchmarks-root PATH`: Path to the directory containing logical benchmark YAML files (default: `./benchmarks`)
- `--file PATH`: Validate a single logical benchmark YAML file or benchmark folder instead of the whole directory
- `-o, --output-format [table|json|yaml]`: Output format (default: `table`)
- `--output-file PATH`: Write results to a file. Format is inferred from the file extension
  (`.json`/`.yaml`) unless `--output-format` is also set

**Examples:**

Validate all logical benchmarks in the default directory:

```bash
nexus validate logical-benchmarks
```

Validate logical benchmarks in a custom directory:

```bash
nexus validate logical-benchmarks --benchmarks-root path/to/benchmarks
```

Validate a single file:

```bash
nexus validate logical-benchmarks --file benchmarks/inference_serving.yaml
```

Get results in JSON format:

```bash
nexus validate logical-benchmarks -o json
```

## nexus list

List various resources in Nexus packages.

### Subcommands

#### nexus list packages

List all Nexus packages discovered in the packages directory.

**Usage:**

```bash
nexus list packages [packages_root]
```

**Arguments:**

- `packages_root` (optional): Path to the packages root directory (default: `./packages`)

**Options:**

- `-o, --output-format [csv|json]`: Output format. Default is table output.
- `--output-file PATH`: File path to write output to. Only used with `-o csv` or `json`.
- `--strict`: Exit with code 1 if any package fails to load due to invalid YAML or schema errors.

**Example:**

```bash
nexus list packages
nexus list packages path/to/packages
nexus list packages -o json
```

#### nexus list experiment-packages

List all experiment packages discovered under the experiments directory. Shows
a table of experiment packages with their folder, requirement specifier(s),
experiment IDs, and logical benchmark bindings. When a folder declares several
packages, their specifiers are listed together.

**Usage:**

```bash
nexus list experiment-packages [experiments_root]
```

**Arguments:**

- `experiments_root` (optional): Path to the experiments root directory (default: `./experiments`)

**Options:**

- `-o, --output-format [csv|json]`: Output format. Default is table output.
- `--output-file PATH`: File path to write output to. Only used with `-o csv` or `json`.
- `--strict`: Exit with code 1 if any experiment package fails to load due to invalid YAML or schema errors.

**Example:**

```bash
nexus list experiment-packages
nexus list experiment-packages path/to/experiments
nexus list experiment-packages -o json
```

#### nexus list experiments

List all benchmark experiments discovered under the experiments directory.

One row is listed per experiment and package, including the experiment `Version` when the package declares one.

**Usage:**

```bash
nexus list experiments [experiments_root]
```

**Arguments:**

- `experiments_root` (optional): Path to the experiments root directory (default: `./experiments`)

**Options:**

- `-o, --output-format [csv|json]`: Output format. Default is table output.
- `--output-file PATH`: File path to write output to. Only used with `-o csv` or `json`.
- `--strict`: Exit with code 1 if any experiment package fails to load due to invalid YAML or schema errors.

**Example:**

```bash
nexus list experiments
nexus list experiments path/to/experiments
nexus list experiments -o json
```

## nexus run

Execute benchmark submissions.

### Subcommands

#### nexus run benchmarks

Execute benchmarks from a GitHub Pull Request. This command identifies new or
changed benchmark submissions in a PR and optionally executes them using the
`ado` CLI.

**Usage:**

```bash
nexus run benchmarks --pr <pr_url> [OPTIONS]
```

!!! warning

    This command requires the [GitHub CLI (`gh`)](https://cli.github.com/) to be installed and
    configured in the command execution environment.

**Required Options:**

- `--pr <pr_url>`: GitHub Pull Request URL (e.g.,
  `https://github.com/IBM/algorithm-nexus/pull/123`)

**Optional Flags:**

- `--remote <path>`: Execute operations on a remote Ray cluster using the
  specified configuration file. When provided, the command automatically
  installs the required benchmark packages in the Ray environment. Read
  [`Running ado on remote Ray clusters`](https://ibm.github.io/ado/latest/user-guide/advanced/remote-execution/)
  to discover the remote context configuration format.
- `--context <path>`: Path to ADO context YAML file (samplestore context). Read
  [`Working with Contexts`](https://ibm.github.io/ado/latest/resources/metastore/#working-with-contexts)
  to discover how to manage contexts.
- `--use-actuator-configuration <mapping>`: Map an `actuatorIdentifier` to an
  `actuatorConfigurationId` using `actuator-id=config-id`. Pass multiple
  mappings either by repeating the flag or as a comma-separated list, for
  example `--use-actuator-configuration actuator-a=cfg-1` or
  `--use-actuator-configuration actuator-a=cfg-1,actuator-b=cfg-2`.
  Experiments in a benchmark's `space.yaml` whose `actuatorIdentifier` matches a
  key will have the corresponding `actuatorConfigurationId` added to the
  operation's `actuatorConfigurationIdentifiers` list.
- `--dry-run`: List benchmark submissions without executing them (dry run)
- `--output-file <path>`: Output file path for execution results. If not
  specified, results are printed to screen.
- `-o, --output-format <format>`: Output format: 'json' or 'yaml'. Can be used
  with or without `--output-file`. When used without `--output-file`, prints
  formatted output to console. When used with `--output-file`, overrides format
  inference from file extension (defaults to json).

**Behavior:**

The command automatically:

1. Checks if the local repository is on the same commit as the PR
2. If not, checks out the PR code to a temporary directory
3. Analyzes the PR to find new or changed benchmark submissions
4. Executes the benchmarks (unless `--dry-run` is specified)
5. Writes results to the output file

**Benchmark Submission Detection:**

A benchmark submission is detected as changed if any file within its directory
is modified in the PR. This includes:

- Changes to `space.yaml` files
- Changes to any other files in the `submissions/<submission-name>/` directory
- New benchmark submission directories (any new folder under `submissions/`)

The detection works for submissions located at:

- `experiments/<experiment>/submissions/<submission>/`

!!! note

    When not running in remote mode (`--remote` not set), the benchmark submissions will be executed with
    `ado` in the local environment. It is the user responsibility to ensure that the required
    experiment package is installed in the local Python environment. The experiment package requirement
    specifier(s) are declared in `experiments/<experiment>/experiment_package.yaml`.
    When several packages are listed (for different versions of an experiment), install the one
    matching the `experimentVersion` you want to run.

**Examples:**

List benchmarks in a PR without executing (dry run):

```bash
nexus run benchmarks --pr https://github.com/IBM/algorithm-nexus/pull/123 --dry-run
```

Execute benchmarks locally:

```bash
nexus run benchmarks --pr https://github.com/IBM/algorithm-nexus/pull/123
```

Execute benchmarks on a remote Ray cluster:

```bash
nexus run benchmarks \
  --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --remote path/to/remote-context.yaml \
  --context path/to/ado-context.yaml
```

Execute benchmarks with actuator configuration mappings:

```bash
nexus run benchmarks \
  --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --use-actuator-configuration actuator-a=cfg-1 \
  --use-actuator-configuration actuator-b=cfg-2
```

Execute benchmarks and save results to a file:

```bash
nexus run benchmarks \
  --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --output-file benchmark_results.json
```

Execute benchmarks and save results in YAML format:

```bash
nexus run benchmarks \
  --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --output-file results.yaml \
  --output-format yaml
```

**Output Format:**

By default, the command outputs results in a human-readable format showing the
status, message, and IDs for each benchmark submission.

To get structured output (JSON or YAML), use the `--output-format` option:

```bash
# Print JSON to console
nexus run benchmarks --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --output-format json

# Print YAML to console
nexus run benchmarks --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --output-format yaml
```

The structured output (JSON) has the following format:

```json
{
    "submissions": [
        {
            "submission_path": "experiments/<experiment>/submissions/test_benchmark",
            "status": "started",
            "message": "Successfully started on Ray cluster with job ID: raysubmit_snRVd4ZqTTKcaR3W | Space ID: space-a009d7-default",
            "space_id": "space-a009d7-default",
            "operation_id": "randomwalk-123456-default",
            "ray_job_id": "raysubmit_snRVd4ZqTTKcaR3W"
        }
    ]
}
```

**Status Values:**

- `success`: Benchmark completed successfully (local execution)
- `started`: Benchmark started on Ray cluster (remote execution)
- `failed`: Benchmark execution failed
- `unknown`: Status could not be determined

**Execution Mode Comparison:**

| Field          | Local Mode (`--remote` not set)                                              | Remote Mode (`--remote` set)                                                 |
| -------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `status`       | `success` (on success)<br>`failed` (on error)<br>`unknown` (if undetermined) | `started` (on success)<br>`failed` (on error)<br>`unknown` (if undetermined) |
| `operation_id` | ADO operation ID                                                             | `null`                                                                       |
| `ray_job_id`   | `null`                                                                       | Ray job ID                                                                   |
| Notes          | Operation completes locally                                                  | Job submitted to Ray cluster                                                 |

When `operation_id` is `null` (in remote mode), users will need to inspect the
Ray job logs to extract the ADO operation ID once execution completes.

In case of failure (either mode), the `status` will be `failed` and the
`message` field will contain the reason for the failure.

**Exit Codes:**

- `0`: All benchmarks executed successfully
- `1`: One or more benchmarks failed or an error occurred
- `130`: Interrupted by user (Ctrl+C)

## Common Workflows

### Validating a New Package

When creating a new Nexus package, validate its structure:

```bash
# Navigate to your package directory
cd packages/my-new-package

# Validate the package
nexus validate package .
```

### Listing Available Resources

View all packages and their resources:

```bash
# List all packages
nexus list packages

# List all experiment packages
nexus list experiment-packages

# List all benchmark experiments
nexus list experiments
```

### Running Benchmarks from a Pull Request

Execute benchmarks from a GitHub PR to validate changes:

```bash
# First, check what benchmarks would be executed (dry run)
nexus run benchmarks \
  --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --dry-run

# Execute benchmarks locally
nexus run benchmarks \
  --pr https://github.com/IBM/algorithm-nexus/pull/123

# Execute benchmarks on a remote Ray cluster
nexus run benchmarks \
  --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --remote config/remote-context.yaml \
  --context config/ado-context.yaml \
  --output-file pr123_results.json

# Execute benchmarks with actuator configuration mappings
nexus run benchmarks \
  --pr https://github.com/IBM/algorithm-nexus/pull/123 \
  --use-actuator-configuration actuator-a=cfg-1,actuator-b=cfg-2
```

The command will:

1. Automatically detect if your local repo is on the PR commit
2. Checkout the PR code if needed (to a temporary directory)
3. Find all new or changed benchmark submissions
4. Execute them and report results

## Exit Codes

All commands follow standard Unix exit code conventions:

- `0`: Success
- `1`: Error (validation failed, resource not found, etc.)

## Next Steps

- Learn about [Nexus Package Structure](../design/nexus_package.md)
- Read the [Contributing Guide](../contributing/index.md)
- Explore [package requirements](../requirements/nexus_package.md)

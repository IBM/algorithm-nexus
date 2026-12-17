# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0

"""Integration tests for CLI validation command."""

from pathlib import Path
from textwrap import dedent

import pytest
from typer.testing import CliRunner

from algorithm_nexus.cli import app

runner = CliRunner()


@pytest.fixture
def temp_package_dir(tmp_path: Path) -> Path:
    """Create a temporary package directory structure."""
    package_dir = tmp_path / "packages" / "test-package"
    package_dir.mkdir(parents=True)
    return package_dir


def create_valid_nexus_yaml(package_dir: Path) -> None:
    """Create a valid nexus.yaml file."""
    nexus_yaml = package_dir / "nexus.yaml"
    nexus_yaml.write_text(
        dedent("""
            package:
              name: "test-package"
            """)
    )


def create_valid_model_structure(
    package_dir: Path, model_name: str = "test-model"
) -> None:
    """Create a valid model directory structure."""
    model_dir = package_dir / "models" / model_name
    model_dir.mkdir(parents=True)

    # Create model.yaml
    model_yaml = model_dir / "model.yaml"
    model_yaml.write_text(
        dedent("""
            model:
              id: "org/test-model"
              owner: "test-team"

              vllm:
                enabled: true
                plugins:
                  io_processors:
                    - "test-processor"
            """)
    )

    # Create optional usage.md
    (model_dir / "usage.md").write_text("# Usage\n\nTest model usage.")


class TestValidPackageStructure:
    """Tests for fully correct package structure."""

    def test_valid_package_passes_validation(self, temp_package_dir: Path) -> None:
        """Test that a fully valid package passes validation."""
        create_valid_nexus_yaml(temp_package_dir)
        create_valid_model_structure(temp_package_dir)

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 0
        assert "Validation Successful" in result.stdout

    def test_valid_package_with_multiple_models(self, temp_package_dir: Path) -> None:
        """Test validation with multiple models."""
        create_valid_nexus_yaml(temp_package_dir)

        # Create model structures with unique HF IDs
        for i, model_name in enumerate(["model-1", "model-2"], start=1):
            model_dir = temp_package_dir / "models" / model_name
            model_dir.mkdir(parents=True)

            model_yaml = model_dir / "model.yaml"
            model_yaml.write_text(
                dedent(f"""
                    model:
                      id: "org/model-{i}"
                    """)
            )

            (model_dir / "usage.md").write_text("# Usage")

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 0
        assert "Validation Successful" in result.stdout


class TestDuplicateHuggingFaceModelIds:
    """Tests for duplicate HuggingFace model ID detection."""

    def test_duplicate_hf_model_ids_detected(self, temp_package_dir: Path) -> None:
        """Test that duplicate HuggingFace model IDs are detected."""
        create_valid_nexus_yaml(temp_package_dir)

        # Create two models with the same HF ID
        for model_name in ["model-1", "model-2"]:
            model_dir = temp_package_dir / "models" / model_name
            model_dir.mkdir(parents=True)

            model_yaml = model_dir / "model.yaml"
            model_yaml.write_text(
                dedent("""
                    model:
                      id: "org/duplicate-model"
                    """)
            )

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 1
        assert "Duplicate HuggingFace model ID" in result.stdout
        assert "org/duplicate-model" in result.stdout
        assert "model-1" in result.stdout
        assert "model-2" in result.stdout

    def test_unique_hf_model_ids_pass_validation(self, temp_package_dir: Path) -> None:
        """Test that unique HuggingFace model IDs pass validation."""
        create_valid_nexus_yaml(temp_package_dir)

        # Create models with different HF IDs
        for i, model_name in enumerate(["model-1", "model-2", "model-3"]):
            model_dir = temp_package_dir / "models" / model_name
            model_dir.mkdir(parents=True)

            model_yaml = model_dir / "model.yaml"
            model_yaml.write_text(
                dedent(f"""
                    model:
                      id: "org/unique-model-{i}"
                    """)
            )

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 0
        assert "Validation Successful" in result.stdout

    def test_duplicate_detection_with_invalid_model(
        self, temp_package_dir: Path
    ) -> None:
        """Test that duplicate detection works even when one model has validation errors."""
        create_valid_nexus_yaml(temp_package_dir)

        # Create first model with duplicate ID
        model_dir_1 = temp_package_dir / "models" / "model-1"
        model_dir_1.mkdir(parents=True)
        (model_dir_1 / "model.yaml").write_text(
            dedent("""
                model:
                  id: "org/duplicate-model"
                """)
        )

        # Create second model with duplicate ID but missing required field
        model_dir_2 = temp_package_dir / "models" / "model-2"
        model_dir_2.mkdir(parents=True)
        (model_dir_2 / "model.yaml").write_text(
            dedent("""
                model:
                  id: "org/duplicate-model"
                """)
        )

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 1
        # Should report the duplicate even if there are other errors
        assert "Duplicate HuggingFace model ID" in result.stdout
        assert "org/duplicate-model" in result.stdout


class TestMissingModelConfig:
    """Tests for missing model configuration files."""

    def test_missing_model_yaml(self, temp_package_dir: Path) -> None:
        """Test that missing model.yaml is detected."""
        create_valid_nexus_yaml(temp_package_dir)

        model_dir = temp_package_dir / "models" / "test-model"
        model_dir.mkdir(parents=True)
        (model_dir / "usage.md").write_text("# Usage")

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 1
        assert "Missing YAML file" in result.stdout


class TestMissingPackageConfig:
    """Tests for missing package configuration."""

    def test_missing_nexus_yaml(self, temp_package_dir: Path) -> None:
        """Test that missing nexus.yaml is detected."""
        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 1
        assert "nexus.yaml" in result.stdout.replace("\n", "")

    def test_empty_nexus_yaml(self, temp_package_dir: Path) -> None:
        """Test that empty nexus.yaml is detected."""
        nexus_yaml = temp_package_dir / "nexus.yaml"
        nexus_yaml.write_text("")

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 1
        assert "empty" in result.stdout.lower()


class TestMalformedPackageConfig:
    """Tests for malformed package configuration."""

    def test_invalid_yaml_syntax_in_nexus(self, temp_package_dir: Path) -> None:
        """Test that invalid YAML syntax in nexus.yaml is detected."""
        nexus_yaml = temp_package_dir / "nexus.yaml"
        nexus_yaml.write_text("package:\n  name: [invalid yaml")

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 1

    def test_yaml_list_instead_of_dict(self, temp_package_dir: Path) -> None:
        """Test that YAML containing a list instead of dict is rejected."""
        nexus_yaml = temp_package_dir / "nexus.yaml"
        nexus_yaml.write_text("- item1\n- item2\n")

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 1
        assert "YAML mapping at the top level" in result.stdout
        assert "got list" in result.stdout

    def test_yaml_string_instead_of_dict(self, temp_package_dir: Path) -> None:
        """Test that YAML containing a string instead of dict is rejected."""
        nexus_yaml = temp_package_dir / "nexus.yaml"
        nexus_yaml.write_text("just a string\n")

        result = runner.invoke(app, ["validate", "package", str(temp_package_dir)])

        assert result.exit_code == 1
        assert "YAML mapping at the top level" in result.stdout
        assert "got str" in result.stdout


def test_validate_experiments_allow_git_host_flag(monkeypatch) -> None:
    """--allow-git-host extends the VCS allowlist for that run only."""
    from algorithm_nexus.commands import validate as validate_module
    from algorithm_nexus.models import ExperimentConfig

    specs = {
        "git+https://github.example.com/org/repo.git@main",
        "git+ssh://git@github.example.org/org/repo.git@main",
    }
    seen: dict[str, set[str]] = {}

    def is_accepted(spec: str) -> bool:
        try:
            ExperimentConfig.model_validate(
                {
                    "experiment_package": [
                        {
                            "requirement_specifier": spec,
                            "experiments": [{"experimentIdentifier": "exp"}],
                        }
                    ]
                }
            )
        except ValueError:
            return False
        return True

    def fake_run(**kwargs) -> tuple[list, int]:
        seen["accepted"] = {spec for spec in specs if is_accepted(spec)}
        return [], 0

    monkeypatch.setattr(validate_module, "_run_experiment_validation", fake_run)

    result = runner.invoke(
        app,
        [
            "validate",
            "experiments",
            "--allow-git-host",
            "github.example.com",
            "--allow-git-host",
            "github.example.org",
        ],
    )
    assert result.exit_code == 0, result.stdout
    assert seen["accepted"] == specs

    # A subsequent run without the flag must not inherit the override.
    result = runner.invoke(app, ["validate", "experiments"])
    assert result.exit_code == 0, result.stdout
    assert seen["accepted"] == set()


def test_validate_experiments_rejects_invalid_allow_git_host(monkeypatch) -> None:
    """A malformed --allow-git-host value fails the command."""
    from algorithm_nexus.commands import validate as validate_module

    monkeypatch.setattr(
        validate_module, "_run_experiment_validation", lambda **kwargs: ([], 0)
    )

    result = runner.invoke(
        app,
        [
            "validate",
            "experiments",
            "--allow-git-host",
            "https://github.example.com",
        ],
    )

    assert result.exit_code == 1

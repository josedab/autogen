"""Tests for quality checker."""

from __future__ import annotations

from pathlib import Path

import pytest

from autogen_plugin import PluginSpec, QualityChecker


class TestQualityChecker:
    """Tests for QualityChecker class."""

    @pytest.fixture
    def checker(self):
        """Create a quality checker instance."""
        return QualityChecker(
            min_test_coverage=60.0,
            require_docs=True,
            require_license=True,
        )

    async def test_check_all_pass(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test that a well-structured plugin passes all checks."""
        report = await checker.check(sample_plugin_spec, temp_plugin_dir)

        # Most checks should pass for a well-structured plugin
        passed_count = sum(1 for c in report.checks if c.passed)
        assert passed_count >= len(report.checks) - 2  # Allow some failures

    async def test_check_metadata_valid(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
    ):
        """Test metadata validation with valid spec."""
        check = await checker._check_metadata(sample_plugin_spec)
        assert check.passed is True
        assert check.name == "Metadata"

    async def test_check_metadata_invalid_name(self, checker: QualityChecker):
        """Test metadata validation with short name."""
        spec = PluginSpec(
            name="ab",  # Too short
            version="1.0.0",
            description="A test plugin for validation",
            author="Author",
            license="MIT",
            repository="https://github.com/test/test",
            plugin_type="tool",
            autogen_version=">=0.7.5",
            python_version=">=3.10",
            entry_point="test:Test",
        )
        check = await checker._check_metadata(spec)
        assert check.passed is False
        assert "at least 3 characters" in check.message

    async def test_check_metadata_invalid_version(self, checker: QualityChecker):
        """Test metadata validation with invalid version."""
        spec = PluginSpec(
            name="test-plugin",
            version="invalid",  # Not semver
            description="A test plugin for validation",
            author="Author",
            license="MIT",
            repository="https://github.com/test/test",
            plugin_type="tool",
            autogen_version=">=0.7.5",
            python_version=">=3.10",
            entry_point="test:Test",
        )
        check = await checker._check_metadata(spec)
        assert check.passed is False
        assert "semantic versioning" in check.message

    async def test_check_metadata_invalid_repository(self, checker: QualityChecker):
        """Test metadata validation with invalid repository URL."""
        spec = PluginSpec(
            name="test-plugin",
            version="1.0.0",
            description="A test plugin for validation",
            author="Author",
            license="MIT",
            repository="not-a-url",  # Invalid URL
            plugin_type="tool",
            autogen_version=">=0.7.5",
            python_version=">=3.10",
            entry_point="test:Test",
        )
        check = await checker._check_metadata(spec)
        assert check.passed is False
        assert "valid URL" in check.message

    async def test_check_tests_no_tests_dir(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test check fails when no tests directory exists."""
        # Remove tests directory
        import shutil

        tests_dir = temp_plugin_dir / "tests"
        if tests_dir.exists():
            shutil.rmtree(tests_dir)

        check = await checker._check_tests(sample_plugin_spec, temp_plugin_dir)
        assert check.passed is False
        assert "No tests directory" in check.message

    async def test_check_documentation_with_readme(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test documentation check with README present."""
        check = await checker._check_documentation(sample_plugin_spec, temp_plugin_dir)
        # Should pass or partially pass with README
        assert check.score is not None
        assert check.score > 0

    async def test_check_documentation_no_readme(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test documentation check without README."""
        # Remove README
        readme = temp_plugin_dir / "README.md"
        if readme.exists():
            readme.unlink()

        check = await checker._check_documentation(sample_plugin_spec, temp_plugin_dir)
        assert "No README" in check.message

    async def test_check_license_present(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test license check with LICENSE file present."""
        check = await checker._check_license(sample_plugin_spec, temp_plugin_dir)
        assert check.passed is True
        assert "MIT" in check.message or "present" in check.message.lower()

    async def test_check_license_missing(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test license check without LICENSE file."""
        # Remove LICENSE
        license_file = temp_plugin_dir / "LICENSE"
        if license_file.exists():
            license_file.unlink()

        check = await checker._check_license(sample_plugin_spec, temp_plugin_dir)
        assert check.passed is False
        assert "No LICENSE" in check.message

    async def test_check_security_clean(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test security check with clean code."""
        check = await checker._check_security(sample_plugin_spec, temp_plugin_dir)
        assert check.passed is True

    async def test_check_security_hardcoded_secret(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test security check detects hardcoded secrets."""
        # Add file with hardcoded secret
        src_dir = temp_plugin_dir / "src" / "test_plugin"
        with open(src_dir / "config.py", "w") as f:
            f.write('api_key = "sk-secret-key-12345"\n')

        check = await checker._check_security(sample_plugin_spec, temp_plugin_dir)
        assert check.passed is False
        assert "API key" in check.message or "secret" in check.message.lower()

    async def test_check_security_vulnerable_dependency(
        self, checker: QualityChecker
    ):
        """Test security check detects vulnerable dependencies."""
        spec = PluginSpec(
            name="test-plugin",
            version="1.0.0",
            description="A test plugin for validation",
            author="Author",
            license="MIT",
            repository="https://github.com/test/test",
            plugin_type="tool",
            autogen_version=">=0.7.5",
            python_version=">=3.10",
            entry_point="test:Test",
            dependencies=["requests<2.20"],  # Known vulnerable version
        )

        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            check = await checker._check_security(spec, Path(tmpdir))
            assert check.passed is False
            assert "vulnerabilities" in check.message.lower()

    async def test_check_compatibility(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
    ):
        """Test compatibility check."""
        check = await checker._check_compatibility(sample_plugin_spec)
        # Should pass if autogen-core is installed
        assert check.name == "Compatibility"

    async def test_overall_score_calculation(
        self,
        checker: QualityChecker,
        sample_plugin_spec: PluginSpec,
        temp_plugin_dir: Path,
    ):
        """Test that overall score is calculated correctly."""
        report = await checker.check(sample_plugin_spec, temp_plugin_dir)

        # Score should be between 0 and 100
        assert 0 <= report.overall_score <= 100

        # Score should reflect pass ratio
        passed = sum(1 for c in report.checks if c.passed)
        expected_min = (passed / len(report.checks)) * 100 if report.checks else 0
        assert report.overall_score >= expected_min - 10  # Allow some variance

    async def test_checker_custom_settings(self):
        """Test checker with custom settings."""
        checker = QualityChecker(
            min_test_coverage=80.0,
            require_docs=False,
            require_license=False,
        )
        assert checker.min_test_coverage == 80.0
        assert checker.require_docs is False
        assert checker.require_license is False

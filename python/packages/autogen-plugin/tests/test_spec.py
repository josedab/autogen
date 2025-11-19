"""Tests for plugin specification models."""

from __future__ import annotations

from datetime import datetime

import pytest
from pydantic import ValidationError

from autogen_plugin import (
    PluginAuthor,
    PluginInfo,
    PluginSpec,
    PluginVersion,
    QualityCheck,
    QualityReport,
)


class TestPluginSpec:
    """Tests for PluginSpec model."""

    def test_create_valid_spec(self, sample_plugin_spec: PluginSpec):
        """Test creating a valid plugin specification."""
        assert sample_plugin_spec.name == "test-plugin"
        assert sample_plugin_spec.version == "1.0.0"
        assert sample_plugin_spec.plugin_type == "tool"
        assert len(sample_plugin_spec.dependencies) == 1

    def test_spec_to_dict(self, sample_plugin_spec: PluginSpec):
        """Test converting spec to dictionary."""
        data = sample_plugin_spec.to_dict()
        assert isinstance(data, dict)
        assert data["name"] == "test-plugin"
        assert data["version"] == "1.0.0"

    def test_spec_from_dict(self, sample_plugin_spec: PluginSpec):
        """Test creating spec from dictionary."""
        data = sample_plugin_spec.to_dict()
        restored = PluginSpec.from_dict(data)
        assert restored.name == sample_plugin_spec.name
        assert restored.version == sample_plugin_spec.version

    def test_spec_missing_required_fields(self):
        """Test that missing required fields raise validation error."""
        with pytest.raises(ValidationError):
            PluginSpec(
                name="test",
                version="1.0.0",
                # Missing other required fields
            )

    def test_spec_invalid_plugin_type(self):
        """Test that invalid plugin type raises validation error."""
        with pytest.raises(ValidationError):
            PluginSpec(
                name="test-plugin",
                version="1.0.0",
                description="Test",
                author="Author",
                license="MIT",
                repository="https://github.com/test/test",
                plugin_type="invalid_type",  # type: ignore
                autogen_version=">=0.7.5",
                python_version=">=3.10",
                entry_point="test:Test",
            )

    def test_spec_optional_fields_default(self):
        """Test that optional fields have correct defaults."""
        spec = PluginSpec(
            name="test-plugin",
            version="1.0.0",
            description="A test plugin",
            author="Author",
            license="MIT",
            repository="https://github.com/test/test",
            plugin_type="tool",
            autogen_version=">=0.7.5",
            python_version=">=3.10",
            entry_point="test:Test",
        )
        assert spec.dependencies == []
        assert spec.tags == []
        assert spec.documentation_url is None
        assert spec.keywords == []


class TestPluginInfo:
    """Tests for PluginInfo model."""

    def test_create_valid_info(self, sample_plugin_info: PluginInfo):
        """Test creating valid plugin info."""
        assert sample_plugin_info.name == "test-plugin"
        assert sample_plugin_info.downloads == 100
        assert sample_plugin_info.rating == 4.5

    def test_info_default_values(self):
        """Test default values for plugin info."""
        info = PluginInfo(
            name="test",
            version="1.0.0",
            description="Test",
            author="Author",
            plugin_type="tool",
        )
        assert info.downloads == 0
        assert info.rating == 0.0
        assert info.rating_count == 0
        assert info.tags == []


class TestQualityCheck:
    """Tests for QualityCheck model."""

    def test_create_passed_check(self):
        """Test creating a passed quality check."""
        check = QualityCheck(
            name="Test Check",
            passed=True,
            message="All tests passed",
            score=100.0,
        )
        assert check.passed is True
        assert check.score == 100.0

    def test_create_failed_check(self):
        """Test creating a failed quality check."""
        check = QualityCheck(
            name="Test Check",
            passed=False,
            message="Tests failed",
        )
        assert check.passed is False
        assert check.score is None


class TestQualityReport:
    """Tests for QualityReport model."""

    def test_create_report(self):
        """Test creating a quality report."""
        checks = [
            QualityCheck(name="Check 1", passed=True, message="OK"),
            QualityCheck(name="Check 2", passed=True, message="OK"),
            QualityCheck(name="Check 3", passed=False, message="Failed"),
        ]
        report = QualityReport(
            passed=False,
            checks=checks,
            overall_score=66.7,
        )
        assert report.passed is False
        assert len(report.checks) == 3
        assert report.overall_score == 66.7

    def test_failed_checks_property(self):
        """Test the failed_checks property."""
        checks = [
            QualityCheck(name="Check 1", passed=True, message="OK"),
            QualityCheck(name="Check 2", passed=False, message="Failed 1"),
            QualityCheck(name="Check 3", passed=False, message="Failed 2"),
        ]
        report = QualityReport(passed=False, checks=checks, overall_score=33.3)

        failed = report.failed_checks
        assert len(failed) == 2
        assert all(not c.passed for c in failed)


class TestPluginVersion:
    """Tests for PluginVersion model."""

    def test_create_version(self):
        """Test creating a plugin version."""
        version = PluginVersion(
            version="1.0.0",
            published_at=datetime.utcnow(),
            changelog="Initial release",
            downloads=100,
        )
        assert version.version == "1.0.0"
        assert version.yanked is False
        assert version.yanked_reason is None


class TestPluginAuthor:
    """Tests for PluginAuthor model."""

    def test_create_author(self):
        """Test creating a plugin author."""
        author = PluginAuthor(
            username="testuser",
            display_name="Test User",
            email="test@example.com",
            url="https://github.com/testuser",
            verified=True,
        )
        assert author.username == "testuser"
        assert author.verified is True

    def test_author_defaults(self):
        """Test default values for author."""
        author = PluginAuthor(username="testuser")
        assert author.display_name is None
        assert author.email is None
        assert author.verified is False

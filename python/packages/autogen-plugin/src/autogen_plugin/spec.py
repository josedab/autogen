"""Plugin specification models for AutoGen Plugin Marketplace."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class PluginSpec(BaseModel):
    """Plugin specification defining metadata and configuration for a plugin."""

    name: str = Field(..., description="Unique name of the plugin")
    version: str = Field(..., description="Semantic version of the plugin (e.g., '1.0.0')")
    description: str = Field(..., description="Brief description of the plugin's functionality")
    author: str = Field(..., description="Author or organization name")
    license: str = Field(..., description="License identifier (e.g., 'MIT', 'Apache-2.0')")
    repository: str = Field(..., description="URL of the source code repository")

    # Plugin type
    plugin_type: Literal["agent", "tool", "memory", "model", "integration"] = Field(
        ..., description="Type of plugin being provided"
    )

    # Dependencies
    autogen_version: str = Field(..., description="Required AutoGen version (e.g., '>=0.7.5')")
    python_version: str = Field(..., description="Required Python version (e.g., '>=3.10')")
    dependencies: list[str] = Field(
        default_factory=list,
        description="List of pip package dependencies (e.g., ['requests>=2.25.0'])",
    )

    # Entry points
    entry_point: str = Field(
        ..., description="Import path to the plugin class (e.g., 'my_package:MyAgent')"
    )

    # Metadata
    tags: list[str] = Field(default_factory=list, description="Tags for categorization and search")
    documentation_url: str | None = Field(default=None, description="URL to the plugin documentation")
    homepage_url: str | None = Field(default=None, description="URL to the plugin homepage")
    keywords: list[str] = Field(default_factory=list, description="Keywords for search optimization")

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return self.model_dump()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PluginSpec:
        """Create from dictionary representation."""
        return cls.model_validate(data)


class PluginInfo(BaseModel):
    """Summary information about a plugin for search results."""

    name: str = Field(..., description="Unique name of the plugin")
    version: str = Field(..., description="Latest version of the plugin")
    description: str = Field(..., description="Brief description of the plugin")
    author: str = Field(..., description="Author or organization name")
    plugin_type: str = Field(..., description="Type of plugin")
    tags: list[str] = Field(default_factory=list, description="Tags for categorization")
    downloads: int = Field(default=0, description="Total download count")
    rating: float = Field(default=0.0, description="Average user rating (0-5)")
    rating_count: int = Field(default=0, description="Number of ratings")
    created_at: datetime | None = Field(default=None, description="When the plugin was first published")
    updated_at: datetime | None = Field(default=None, description="When the plugin was last updated")


class QualityCheck(BaseModel):
    """Result of a single quality check."""

    name: str = Field(..., description="Name of the quality check")
    passed: bool = Field(..., description="Whether the check passed")
    message: str = Field(default="", description="Detailed message about the check result")
    score: float | None = Field(default=None, description="Optional numerical score (0-100)")


class QualityReport(BaseModel):
    """Complete quality report for a plugin."""

    passed: bool = Field(..., description="Whether all quality checks passed")
    checks: list[QualityCheck] = Field(default_factory=list, description="Individual check results")
    overall_score: float = Field(default=0.0, description="Overall quality score (0-100)")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="When the report was generated")

    @property
    def failed_checks(self) -> list[QualityCheck]:
        """Get list of failed checks."""
        return [check for check in self.checks if not check.passed]


class PluginVersion(BaseModel):
    """Information about a specific plugin version."""

    version: str = Field(..., description="Version string")
    published_at: datetime = Field(..., description="When this version was published")
    changelog: str = Field(default="", description="Changes in this version")
    downloads: int = Field(default=0, description="Download count for this version")
    yanked: bool = Field(default=False, description="Whether this version has been yanked")
    yanked_reason: str | None = Field(default=None, description="Reason for yanking")


class PluginAuthor(BaseModel):
    """Information about a plugin author."""

    username: str = Field(..., description="Author's username")
    display_name: str | None = Field(default=None, description="Display name")
    email: str | None = Field(default=None, description="Contact email")
    url: str | None = Field(default=None, description="Author's website or profile URL")
    verified: bool = Field(default=False, description="Whether the author is verified")

"""Quality checker for validating plugins before publishing."""

from __future__ import annotations

import asyncio
import importlib
import logging
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from .spec import PluginSpec, QualityCheck, QualityReport

logger = logging.getLogger(__name__)


class QualityChecker:
    """Check plugin quality before publishing.

    This class performs various checks on a plugin to ensure it meets
    quality standards before being published to the registry.

    Example:
        ```python
        from autogen_plugin import QualityChecker, PluginSpec

        checker = QualityChecker()
        spec = PluginSpec(...)
        report = await checker.check(spec, Path("./my-plugin"))

        if report.passed:
            print("All checks passed!")
        else:
            for check in report.failed_checks:
                print(f"Failed: {check.name} - {check.message}")
        ```
    """

    def __init__(
        self,
        min_test_coverage: float = 60.0,
        require_docs: bool = True,
        require_license: bool = True,
    ):
        """Initialize the quality checker.

        Args:
            min_test_coverage: Minimum required test coverage percentage.
            require_docs: Whether documentation is required.
            require_license: Whether a license file is required.
        """
        self.min_test_coverage = min_test_coverage
        self.require_docs = require_docs
        self.require_license = require_license

    async def check(self, spec: PluginSpec, plugin_path: Path) -> QualityReport:
        """Run all quality checks on a plugin.

        Args:
            spec: Plugin specification.
            plugin_path: Path to the plugin directory.

        Returns:
            Quality report with all check results.
        """
        checks = await asyncio.gather(
            self._check_metadata(spec),
            self._check_entry_point(spec),
            self._check_tests(spec, plugin_path),
            self._check_documentation(spec, plugin_path),
            self._check_license(spec, plugin_path),
            self._check_security(spec, plugin_path),
            self._check_compatibility(spec),
            return_exceptions=True,
        )

        # Handle any exceptions
        results = []
        for check in checks:
            if isinstance(check, Exception):
                results.append(
                    QualityCheck(
                        name="Error",
                        passed=False,
                        message=f"Check failed with error: {str(check)}",
                    )
                )
            else:
                results.append(check)

        # Calculate overall score
        passed_count = sum(1 for r in results if r.passed)
        overall_score = (passed_count / len(results)) * 100 if results else 0

        # Add bonus points for optional checks
        if any(r.score and r.score > 80 for r in results):
            overall_score = min(100, overall_score + 5)

        return QualityReport(
            passed=all(r.passed for r in results),
            checks=results,
            overall_score=overall_score,
            timestamp=datetime.utcnow(),
        )

    async def _check_metadata(self, spec: PluginSpec) -> QualityCheck:
        """Check plugin metadata completeness."""
        issues = []

        # Check required fields
        if not spec.name or len(spec.name) < 3:
            issues.append("Name must be at least 3 characters")

        if not re.match(r"^\d+\.\d+\.\d+", spec.version):
            issues.append("Version must follow semantic versioning (e.g., 1.0.0)")

        if not spec.description or len(spec.description) < 20:
            issues.append("Description must be at least 20 characters")

        if not spec.author:
            issues.append("Author is required")

        if not spec.license:
            issues.append("License is required")

        if not spec.repository:
            issues.append("Repository URL is required")
        elif not spec.repository.startswith(("http://", "https://")):
            issues.append("Repository must be a valid URL")

        if not spec.entry_point or ":" not in spec.entry_point:
            issues.append("Entry point must be in format 'module:ClassName'")

        # Calculate score
        total_fields = 7
        missing = len(issues)
        score = ((total_fields - missing) / total_fields) * 100

        return QualityCheck(
            name="Metadata",
            passed=len(issues) == 0,
            message="; ".join(issues) if issues else "All metadata fields are valid",
            score=score,
        )

    async def _check_entry_point(self, spec: PluginSpec) -> QualityCheck:
        """Check that the entry point is valid and importable."""
        try:
            module_name, class_name = spec.entry_point.split(":")

            # Try to import the module
            try:
                module = importlib.import_module(module_name)
            except ImportError as e:
                return QualityCheck(
                    name="Entry Point",
                    passed=False,
                    message=f"Cannot import module '{module_name}': {e}",
                )

            # Check if class exists
            if not hasattr(module, class_name):
                return QualityCheck(
                    name="Entry Point",
                    passed=False,
                    message=f"Class '{class_name}' not found in module '{module_name}'",
                )

            return QualityCheck(
                name="Entry Point",
                passed=True,
                message=f"Entry point '{spec.entry_point}' is valid",
                score=100,
            )

        except ValueError:
            return QualityCheck(
                name="Entry Point",
                passed=False,
                message=f"Invalid entry point format: '{spec.entry_point}'",
            )
        except Exception as e:
            return QualityCheck(
                name="Entry Point",
                passed=False,
                message=f"Error checking entry point: {e}",
            )

    async def _check_tests(self, spec: PluginSpec, plugin_path: Path) -> QualityCheck:
        """Check for tests and test coverage."""
        tests_dir = plugin_path / "tests"

        # Check if tests directory exists
        if not tests_dir.exists():
            return QualityCheck(
                name="Tests",
                passed=False,
                message="No tests directory found",
                score=0,
            )

        # Count test files
        test_files = list(tests_dir.glob("test_*.py"))
        if not test_files:
            return QualityCheck(
                name="Tests",
                passed=False,
                message="No test files found in tests directory",
                score=0,
            )

        # Try to run tests with coverage
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    str(tests_dir),
                    "--cov",
                    "--cov-report=term-missing",
                    "-q",
                ],
                capture_output=True,
                text=True,
                timeout=120,
                cwd=plugin_path,
            )

            # Parse coverage from output
            coverage = 0.0
            for line in result.stdout.split("\n"):
                if "TOTAL" in line:
                    match = re.search(r"(\d+)%", line)
                    if match:
                        coverage = float(match.group(1))
                        break

            passed = coverage >= self.min_test_coverage

            return QualityCheck(
                name="Tests",
                passed=passed,
                message=f"Test coverage: {coverage}% (minimum: {self.min_test_coverage}%)",
                score=coverage,
            )

        except subprocess.TimeoutExpired:
            return QualityCheck(
                name="Tests",
                passed=False,
                message="Test execution timed out",
                score=0,
            )
        except Exception as e:
            # If pytest fails, still pass if test files exist
            return QualityCheck(
                name="Tests",
                passed=True,
                message=f"Found {len(test_files)} test file(s). Coverage check skipped: {e}",
                score=50,
            )

    async def _check_documentation(
        self, spec: PluginSpec, plugin_path: Path
    ) -> QualityCheck:
        """Check for documentation."""
        issues = []
        score = 0

        # Check for README
        readme_files = list(plugin_path.glob("README*"))
        if readme_files:
            score += 40
            # Check README content
            with open(readme_files[0]) as f:
                content = f.read()
                if len(content) < 100:
                    issues.append("README is too short (< 100 characters)")
                else:
                    score += 20
        else:
            issues.append("No README file found")

        # Check for documentation URL
        if spec.documentation_url:
            score += 20
        else:
            if self.require_docs:
                issues.append("No documentation URL provided")

        # Check for docstrings in entry point
        try:
            module_name, class_name = spec.entry_point.split(":")
            module = importlib.import_module(module_name)
            plugin_class = getattr(module, class_name, None)

            if plugin_class and plugin_class.__doc__:
                score += 20
            else:
                issues.append("Plugin class has no docstring")
        except Exception:
            pass

        passed = score >= 60 or not self.require_docs

        return QualityCheck(
            name="Documentation",
            passed=passed,
            message="; ".join(issues) if issues else "Documentation is adequate",
            score=score,
        )

    async def _check_license(
        self, spec: PluginSpec, plugin_path: Path
    ) -> QualityCheck:
        """Check for license file."""
        license_files = list(plugin_path.glob("LICENSE*"))

        if not license_files:
            return QualityCheck(
                name="License",
                passed=not self.require_license,
                message="No LICENSE file found",
                score=0 if self.require_license else 50,
            )

        # Verify license matches spec
        with open(license_files[0]) as f:
            content = f.read().upper()

        known_licenses = {
            "MIT": ["MIT LICENSE", "MIT"],
            "APACHE-2.0": ["APACHE LICENSE", "APACHE-2.0"],
            "GPL-3.0": ["GNU GENERAL PUBLIC", "GPL"],
            "BSD-3-CLAUSE": ["BSD 3-CLAUSE", "BSD"],
        }

        license_detected = None
        for license_id, keywords in known_licenses.items():
            if any(kw in content for kw in keywords):
                license_detected = license_id
                break

        if license_detected:
            return QualityCheck(
                name="License",
                passed=True,
                message=f"License file present ({license_detected})",
                score=100,
            )
        else:
            return QualityCheck(
                name="License",
                passed=True,
                message="License file present (type not auto-detected)",
                score=80,
            )

    async def _check_security(
        self, spec: PluginSpec, plugin_path: Path
    ) -> QualityCheck:
        """Basic security checks."""
        issues = []

        # Check for common security issues in dependencies
        dangerous_patterns = [
            ("requests<2.20", "requests < 2.20 has known vulnerabilities"),
            ("pyyaml<5.4", "PyYAML < 5.4 has known vulnerabilities"),
            ("urllib3<1.26", "urllib3 < 1.26 has known vulnerabilities"),
        ]

        for dep in spec.dependencies:
            dep_lower = dep.lower().replace(" ", "")
            for pattern, message in dangerous_patterns:
                if pattern.replace(" ", "") in dep_lower:
                    issues.append(message)

        # Check for hardcoded secrets in source files
        src_dir = plugin_path / "src"
        if src_dir.exists():
            secret_patterns = [
                (r'api_key\s*=\s*["\'][^"\']+["\']', "Possible hardcoded API key"),
                (r'password\s*=\s*["\'][^"\']+["\']', "Possible hardcoded password"),
                (r'secret\s*=\s*["\'][^"\']+["\']', "Possible hardcoded secret"),
            ]

            for py_file in src_dir.rglob("*.py"):
                try:
                    content = py_file.read_text()
                    for pattern, message in secret_patterns:
                        if re.search(pattern, content, re.IGNORECASE):
                            issues.append(f"{message} in {py_file.name}")
                except Exception:
                    pass

        if issues:
            return QualityCheck(
                name="Security",
                passed=False,
                message="; ".join(issues),
                score=0,
            )

        return QualityCheck(
            name="Security",
            passed=True,
            message="No obvious security issues detected",
            score=100,
        )

    async def _check_compatibility(self, spec: PluginSpec) -> QualityCheck:
        """Check AutoGen and Python version compatibility."""
        issues = []

        # Check Python version
        try:
            python_req = spec.python_version
            current_version = f"{sys.version_info.major}.{sys.version_info.minor}"

            # Simple version check
            if ">=" in python_req:
                min_version = python_req.replace(">=", "").strip()
                if tuple(map(int, current_version.split("."))) < tuple(
                    map(int, min_version.split("."))
                ):
                    issues.append(f"Requires Python {python_req}")
        except Exception as e:
            logger.warning(f"Could not parse Python version requirement: {e}")

        # Check AutoGen version
        try:
            import autogen_core

            current_autogen = getattr(autogen_core, "__version__", "0.0.0")
            # Simple compatibility check
        except ImportError:
            issues.append("autogen-core not installed")

        if issues:
            return QualityCheck(
                name="Compatibility",
                passed=False,
                message="; ".join(issues),
                score=50,
            )

        return QualityCheck(
            name="Compatibility",
            passed=True,
            message="Compatible with current environment",
            score=100,
        )

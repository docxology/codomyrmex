from collections.abc import Mapping


def _command_error(commands: object) -> str | None:
    """Describe an invalid command list before any part of it can run."""
    if not isinstance(commands, list):
        return "Commands must be a list"
    if not commands:
        return "Commands list cannot be empty"
    if any(not isinstance(cmd, str) or not cmd.strip() for cmd in commands):
        return "Commands must be nonblank strings"
    return None


class PipelineValidationMixin:
    """Mixin for pipeline, stage, and job validation logic."""

    def validate_pipeline_config(self, config: dict) -> tuple[bool, list[str]]:
        """
        Validate pipeline configuration with detailed error reporting.

        Args:
            config: Pipeline configuration dictionary

        Returns:
            tuple of (is_valid, list_of_errors)
        """
        errors = []

        # Validate required fields
        required_fields = ["name", "stages"]
        for field in required_fields:
            if field not in config:
                errors.append(f"Missing required field: {field}")

        if "name" in config:
            if not isinstance(config["name"], str):
                errors.append("Pipeline name must be a string")
            elif not config["name"].strip():
                errors.append("Pipeline name cannot be empty")

        if "stages" in config:
            stages = config["stages"]
            if isinstance(stages, list) and not stages:
                errors.append("Pipeline must define at least one stage")
            else:
                errors.extend(self._validate_stage_configs(stages))

        # Validate triggers if present
        if "triggers" in config:
            if not isinstance(config["triggers"], list):
                errors.append("Triggers must be a list")
            else:
                valid_triggers = ["push", "pull_request", "manual", "schedule"]
                for trigger in config["triggers"]:
                    if trigger not in valid_triggers:
                        errors.append(
                            f"Invalid trigger: {trigger}. Must be one of {valid_triggers}"
                        )

        # Validate timeout if present
        if "timeout" in config and (
            not isinstance(config["timeout"], (int, float)) or config["timeout"] <= 0
        ):
            errors.append("Timeout must be a positive number")

        return len(errors) == 0, errors

    def _validate_stage_configs(
        self, stages: list[dict], *, check_jobs: bool = True
    ) -> list[str]:
        """Validate stage definitions before indexing or filling defaults."""
        if not isinstance(stages, list):
            return ["Stages must be a list"]

        errors = []
        seen = set()
        for i, stage in enumerate(stages):
            if not isinstance(stage, Mapping):
                errors.append(f"Stage {i}: Stage must be a mapping")
                continue
            name = stage.get("name")
            if isinstance(name, str):
                if name in seen:
                    errors.append(f"Stage names must be unique: {name!r}")
                seen.add(name)
            errors.extend(self._validate_stage_config(stage, i, check_jobs=check_jobs))
        return errors

    def _validate_stage_config(
        self, stage: dict, stage_index: int, *, check_jobs: bool = True
    ) -> list[str]:
        """Validate a single stage configuration."""
        errors = []
        prefix = f"Stage {stage_index}"

        # Validate required stage fields
        if "name" not in stage:
            errors.append(f"{prefix}: Missing required field 'name'")
        elif not isinstance(stage["name"], str):
            errors.append(f"{prefix}: Stage name must be a string")

        dependencies = stage.get("dependencies", [])
        if not isinstance(dependencies, list):
            errors.append(f"{prefix}: Dependencies must be a list")
        elif any(not isinstance(dep, str) for dep in dependencies):
            errors.append(f"{prefix}: Dependencies must be stage names")

        if not check_jobs:
            return errors

        if not isinstance(stage.get("allow_failure", False), bool):
            errors.append(f"{prefix}: allow_failure must be a boolean")

        if "jobs" not in stage:
            errors.append(f"{prefix}: Missing required field 'jobs'")
        elif not isinstance(stage["jobs"], list):
            errors.append(f"{prefix}: Jobs must be a list")
        else:
            # Validate each job
            for j, job in enumerate(stage["jobs"]):
                job_errors = self._validate_job_config(job, stage_index, j)
                errors.extend(job_errors)

        return errors

    def _validate_job_config(
        self, job: dict, stage_index: int, job_index: int
    ) -> list[str]:
        """Validate a single job configuration."""
        errors = []
        prefix = f"Stage {stage_index}, Job {job_index}"
        if not isinstance(job, Mapping):
            return [f"{prefix}: Job must be a mapping"]

        # Validate required job fields
        if "name" not in job:
            errors.append(f"{prefix}: Missing required field 'name'")
        elif not isinstance(job["name"], str):
            errors.append(f"{prefix}: Job name must be a string")

        if "commands" not in job:
            errors.append(f"{prefix}: Missing required field 'commands'")
        elif error := _command_error(job["commands"]):
            errors.append(f"{prefix}: {error}")

        # Validate optional fields
        if not isinstance(job.get("allow_failure", False), bool):
            errors.append(f"{prefix}: allow_failure must be a boolean")

        if "timeout" in job and (
            not isinstance(job["timeout"], (int, float)) or job["timeout"] <= 0
        ):
            errors.append(f"{prefix}: Timeout must be a positive number")

        if "retry_count" in job and (
            not isinstance(job["retry_count"], int) or job["retry_count"] < 0
        ):
            errors.append(f"{prefix}: Retry count must be a non-negative integer")

        return errors

    def get_stage_dependencies(self, stages: list[dict]) -> dict[str, list[str]]:
        """
        Extract stage dependencies from stage list.

        Args:
            stages: list of stage dictionaries

        Returns:
            Dictionary mapping stage names to dependency lists
        """
        dependencies = {}
        for stage in stages:
            stage_name = stage["name"]
            deps = stage.get("dependencies", [])
            dependencies[stage_name] = deps

        return dependencies

    def validate_stage_dependencies(self, stages: list[dict]) -> tuple[bool, list[str]]:
        """
        Validate stage dependency graph.

        Args:
            stages: list of stage dictionaries

        Returns:
            tuple of (is_valid, list_of_errors)
        """
        errors = self._validate_stage_configs(stages, check_jobs=False)
        if errors:
            return False, errors
        stage_names = {stage["name"] for stage in stages}
        dependencies = self.get_stage_dependencies(stages)

        # Check for missing dependencies
        for stage_name, deps in dependencies.items():
            for dep in deps:
                if dep not in stage_names:
                    errors.append(
                        f"Stage '{stage_name}' depends on missing stage '{dep}'"
                    )

        # Check for self-dependencies
        for stage_name, deps in dependencies.items():
            if stage_name in deps:
                errors.append(f"Stage '{stage_name}' cannot depend on itself")

        # Check for cycles (simplified check)
        visited = set()
        rec_stack = set()

        def has_cycle(node: str) -> bool:
            visited.add(node)
            rec_stack.add(node)

            for neighbor in dependencies.get(node, []):
                if neighbor not in visited:
                    if has_cycle(neighbor):
                        return True
                elif neighbor in rec_stack:
                    return True

            rec_stack.remove(node)
            return False

        for stage_name in stage_names:
            if stage_name not in visited and has_cycle(stage_name):
                errors.append(f"Cycle detected involving stage '{stage_name}'")
                break  # Only report first cycle

        return len(errors) == 0, errors

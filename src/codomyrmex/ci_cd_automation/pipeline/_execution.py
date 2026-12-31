import asyncio
import concurrent.futures
import fnmatch
import os
import shlex
import subprocess
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from codomyrmex.logging_monitoring import get_logger

from ._validation import _command_error
from .models import (
    Pipeline,
    PipelineJob,
    PipelineStage,
    PipelineStatus,
)

logger = get_logger(__name__)


class PipelineExecutionMixin:
    """Mixin for async/sync pipeline, stage, and job execution."""

    def _check_execution_stages(self, stages: list[dict]) -> None:
        """Reject invalid stages before any independent work can start."""
        errors = self._validate_stage_configs(stages)
        if errors:
            raise ValueError("; ".join(errors))

    async def _execute_pipeline_stages(self, pipeline: Pipeline):
        """Execute pipeline stages in dependency order."""
        self._check_execution_stages([stage.to_dict() for stage in pipeline.stages])
        successful_stages = set()

        for stage in pipeline.stages:
            # Check if all dependencies are satisfied
            if not all(dep in successful_stages for dep in stage.dependencies):
                logger.warning(
                    "Skipping stage %s due to unsatisfied dependencies", stage.name
                )
                stage.status = PipelineStatus.SKIPPED
                for job in stage.jobs:
                    job.status = PipelineStatus.SKIPPED
                continue

            # Execute stage
            await self._execute_stage(stage, pipeline.variables)
            if stage.status == PipelineStatus.SUCCESS:
                successful_stages.add(stage.name)

    async def _execute_stage(self, stage: PipelineStage, global_vars: dict[str, str]):
        """Execute a pipeline stage."""
        stage.status = PipelineStatus.RUNNING
        stage.start_time = datetime.now(UTC)

        logger.info("Executing stage: %s", stage.name)

        try:
            if stage.parallel:
                # Execute jobs in parallel
                await self._execute_jobs_parallel(
                    stage.jobs, {**global_vars, **stage.environment}
                )
            else:
                # Execute jobs sequentially
                for job in stage.jobs:
                    await self._execute_job(job, {**global_vars, **stage.environment})

            # Determine stage status
            failed_jobs = [
                job
                for job in stage.jobs
                if job.status == PipelineStatus.FAILURE and not job.allow_failure
            ]
            if failed_jobs and not stage.allow_failure:
                stage.status = PipelineStatus.FAILURE
            else:
                stage.status = PipelineStatus.SUCCESS

        except Exception as e:
            stage.status = (
                PipelineStatus.SUCCESS
                if stage.allow_failure
                else PipelineStatus.FAILURE
            )
            logger.error("Stage %s failed: %s", stage.name, e)

        stage.end_time = datetime.now(UTC)

    async def _execute_jobs_parallel(
        self, jobs: list[PipelineJob], env_vars: dict[str, str]
    ):
        """Execute jobs in parallel."""
        tasks = []
        for job in jobs:
            task = asyncio.create_task(self._execute_job(job, env_vars))
            tasks.append(task)

        await asyncio.gather(*tasks, return_exceptions=True)

    async def _execute_job(self, job: PipelineJob, env_vars: dict[str, str]):
        """Execute a single job."""
        job.status = PipelineStatus.RUNNING
        job.start_time = datetime.now(UTC)

        logger.info("Executing job: %s", job.name)

        try:
            if error := _command_error(job.commands):
                raise ValueError(error)
            env_vars = {**env_vars, **job.environment}
            for cmd in job.commands:
                resolved_cmd = self._substitute_variables(cmd, env_vars)
                retries_left = job.retry_count
                while True:
                    result = await self._run_command_async(
                        resolved_cmd, job.timeout, env_vars
                    )
                    job.output += result.get("stdout", "")
                    job.error += result.get("stderr", "")
                    if result["returncode"] == 0:
                        break
                    if retries_left <= 0:
                        raise RuntimeError(f"Command failed: {resolved_cmd}")
                    retries_left -= 1
                    logger.warning("Job %s failed, retrying command", job.name)

            job.status = PipelineStatus.SUCCESS

        except Exception as e:
            job.status = PipelineStatus.FAILURE
            job.error += str(e)
            logger.error("Job %s failed: %s", job.name, e)

            if not job.allow_failure:
                raise
        finally:
            job.end_time = datetime.now(UTC)

    async def _run_command_async(
        self, command: str, timeout: int, env_vars: dict[str, str]
    ) -> dict[str, Any]:
        """Run a command asynchronously."""

        def run_cmd():
            try:
                env = os.environ.copy()
                env.update(env_vars)

                result = subprocess.run(
                    command,
                    shell=True,  # nosec B602
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    env=env,
                )

                return {
                    "returncode": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                }

            except subprocess.TimeoutExpired:
                return {
                    "returncode": -1,
                    "stdout": "",
                    "stderr": f"Command timed out after {timeout} seconds",
                }
            except Exception as e:
                return {"returncode": -1, "stdout": "", "stderr": str(e)}

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, run_cmd)

    def _substitute_variables(self, text: str, variables: dict[str, str]) -> str:
        """Substitute variables in text, shell-quoting values."""
        for key, value in variables.items():
            quoted = shlex.quote(value)
            text = text.replace(f"${{{key}}}", quoted)
            text = text.replace(f"${key}", quoted)
        return text

    def parallel_pipeline_execution(self, stages: list[dict]) -> dict:
        """Run trusted stage commands locally, respecting successful dependencies."""
        self._check_execution_stages(stages)
        pending = {stage["name"]: stage for stage in stages}

        results = {}
        running = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            while pending or running:
                ready = [
                    name
                    for name, stage in pending.items()
                    if all(dep in results for dep in stage.get("dependencies", []))
                ]
                if not ready and not running:
                    for name in pending:
                        results[name] = {
                            "stage_name": name,
                            "status": "skipped",
                            "error": "Unresolved stage dependencies",
                        }
                    break

                for name in ready:
                    stage = pending.pop(name)
                    deps = stage.get("dependencies", [])
                    if any(results[dep]["status"] != "completed" for dep in deps):
                        results[name] = {"stage_name": name, "status": "skipped"}
                    else:
                        future = executor.submit(self._execute_stage_parallel, stage)
                        running[future] = name

                if not running:
                    continue
                done, _ = concurrent.futures.wait(
                    running, return_when=concurrent.futures.FIRST_COMPLETED
                )
                for future in done:
                    results[running.pop(future)] = future.result()

        return {
            "total_stages": len(stages),
            "completed_stages": sum(
                r["status"] == "completed" for r in results.values()
            ),
            "failed_stages": sum(r["status"] == "failed" for r in results.values()),
            "stage_results": results,
        }

    def _execute_stage_parallel(self, stage: dict) -> dict:
        """Use the regular stage executor in this stage's worker thread."""
        try:
            parsed = self._parse_pipeline_config({"stages": [stage]}).stages[0]
            asyncio.run(self._execute_stage(parsed, {}))
            statuses = {
                PipelineStatus.SUCCESS: "completed",
                PipelineStatus.FAILURE: "failed",
            }
            return {
                "stage_name": parsed.name,
                "status": statuses[parsed.status],
                "job_count": len(parsed.jobs),
                "jobs": [
                    {
                        "name": job.name,
                        "status": statuses.get(job.status, "skipped"),
                        "duration": (job.end_time - job.start_time).total_seconds()
                        if job.start_time and job.end_time
                        else 0.0,
                    }
                    for job in parsed.jobs
                ],
                "duration": (parsed.end_time - parsed.start_time).total_seconds()
                if parsed.start_time and parsed.end_time
                else 0.0,
            }
        except Exception as e:
            return {
                "stage_name": stage.get("name") if isinstance(stage, Mapping) else None,
                "status": "failed",
                "error": str(e),
            }

    def conditional_stage_execution(self, stage: dict, conditions: dict) -> bool:
        """
        Evaluate conditions for stage execution.

        Args:
            stage: Stage dictionary
            conditions: Global condition variables

        Returns:
            True if stage should execute
        """
        # Check if stage has conditions
        if "conditions" not in stage:
            return True  # No conditions means always execute

        stage_conditions = stage["conditions"]

        # Evaluate branch conditions
        if "branch" in stage_conditions:
            branch_pattern = stage_conditions["branch"]
            current_branch = conditions.get("branch", "")
            if not self._matches_pattern(current_branch, branch_pattern):
                return False

        # Evaluate environment conditions
        if "environment" in stage_conditions:
            env_conditions = stage_conditions["environment"]
            for env_var, expected_value in env_conditions.items():
                actual_value = conditions.get(f"env_{env_var}")
                if actual_value != expected_value:
                    return False

        # Evaluate custom conditions
        if "custom" in stage_conditions:
            custom_condition = stage_conditions["custom"]
            # Simple evaluation (could be extended with a proper expression evaluator)
            if isinstance(custom_condition, str):
                # Very basic condition evaluation
                if "failure" in custom_condition.lower():
                    has_failures = conditions.get("has_previous_failures", False)
                    if has_failures:
                        return True
                elif "success" in custom_condition.lower():
                    has_failures = conditions.get("has_previous_failures", False)
                    if not has_failures:
                        return True

        return True

    def _matches_pattern(self, value: str, pattern: str) -> bool:
        """Simple pattern matching for conditions."""
        return fnmatch.fnmatch(value, pattern)

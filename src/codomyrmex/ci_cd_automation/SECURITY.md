# Security Policy for CI/CD Automation Module

This document outlines security procedures and policies for the CI/CD Automation module.

## Reporting a Vulnerability

If you discover a security vulnerability within this module, please report it to us as soon as possible.
We take all security reports seriously.

**DO NOT report security vulnerabilities through public GitHub issues.**

Instead, please email the project maintainers with the subject line: "SECURITY Vulnerability Report: CI/CD Automation Module - Security Issue".

Please include the following information in your report:

- A description of the vulnerability and its potential impact.
- Steps to reproduce the vulnerability, including any specific configurations or conditions required.
- Any proof-of-concept code or examples.
- The version(s) of the module affected.
- Your name and contact information (optional).

We aim to acknowledge receipt of your vulnerability report within 2-3 business days and will work with you to understand and remediate the issue.

## Security Updates

Security patches and updates for this module will be documented in the project CHANGELOG and released as part of regular version updates. Critical vulnerabilities may warrant out-of-band releases.

## Scope

This security policy applies only to the `ci_cd_automation` module within the Codomyrmex project.

## Threat Model

### Security Considerations

1. **Deployment Credentials**
   - **Threat**: Exposure of deployment credentials, API keys, or access tokens could lead to unauthorized system access
   - **Mitigation**: Use encrypted credential storage, implement secret management, never log sensitive credentials

2. **Pipeline Injection**
   - **Threat**: Malicious pipeline configurations or scripts could execute arbitrary code in deployment environments
   - **Mitigation**: Validate pipeline configurations, sanitize script inputs, implement execution sandboxing

3. **Artifact Tampering**
   - **Threat**: Compromised build artifacts could be deployed to production systems
   - **Mitigation**: Verify artifact integrity, use cryptographic signatures, implement artifact validation

4. **Unauthorized Deployments**
   - **Threat**: Unauthorized users could trigger deployments or modify deployment configurations
   - **Mitigation**: Implement authentication and authorization, use role-based access control, audit deployment actions

5. **Health Check Manipulation**
   - **Threat**: Malicious health check endpoints could provide false positive results
   - **Mitigation**: Validate health check responses, implement multiple health check mechanisms, use secure endpoints

## MCP Pipeline Tool Admission

The MCP tools in `codomyrmex.ci_cd_automation.mcp_tools` (`pipeline_list`, `pipeline_run`, and `build_status`) do not accept caller-supplied filesystem paths (`config_path` or `workspace_dir`). Arbitrary pipeline config execution remains exclusively on the trusted local Python/CLI API (`run_pipeline()` and `PipelineManager`).

- **`CODOMYRMEX_MCP_PIPELINE_REGISTRY`**: Operator-configured absolute, non-symlink JSON file mapping canonical pipeline IDs (`^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`, no `..`) to absolute, non-symlink `.yaml`/`.yml`/`.json` pipeline definitions. Malformed registries fail closed with `PIPELINE_POLICY_INVALID`.
- **`CODOMYRMEX_MCP_ALLOWED_PIPELINES`**: Operator-configured comma-separated list of unique exact pipeline IDs authorized for non-dry-run `pipeline_run` execution. Unset or whitespace-only configuration denies execution with `PIPELINE_EXECUTION_DISABLED`; wildcards, duplicates, empty entries, invalid IDs, or values exceeding 1024 characters invalidate the whole configuration with `PIPELINE_POLICY_INVALID`.
- **`CODOMYRMEX_MCP_PIPELINE_WORKSPACE`**: Optional operator-configured absolute, non-symlink directory used for persisted `PipelineMonitor` metrics and pipeline execution workspaces.
- **Parent-directory and workspace isolation**: `O_NOFOLLOW` protects only the final path component. Operators must keep the registry file, every registered pipeline config file, and **all of their parent directories** operator-owned, read-only to the MCP process, and strictly outside any MCP-writable workspace or working directory. When `CODOMYRMEX_MCP_PIPELINE_WORKSPACE` is configured, registry or config files resolving inside that workspace are rejected with `PIPELINE_POLICY_INVALID`.
- **Output and error disclosure**: Every policy check rereads the host environment on each invocation and maps reviewed policy refusals to `ACCESS_DENIED` on raw `MCPServer` dispatch. MCP responses omit `config_path` and `workspace_dir` fields, and unexpected internal exceptions are logged server-side and returned as generic error messages (never raw `str(exc)`). However, authorized `pipeline_run` executions intentionally return the registered pipeline's `job.output`, `job.error`, and configuration validation messages, and `build_status` returns persisted `recent_failures` messages from `PipelineMonitor`; operators must treat stdout/stderr of authorized pipelines as caller-visible and avoid emitting secrets or sensitive host paths from registered commands.

## Best Practices for Using This Module

- Always use the latest stable version of the module.
- Store deployment credentials securely using secret management systems.
- Validate all pipeline configurations before execution.
- Use signed artifacts and verify signatures before deployment.
- Implement proper authentication and authorization for deployment operations.
- Monitor deployment activities and audit logs regularly.
- Use secure channels for all deployment communications.
- Follow the principle of least privilege when configuring deployment permissions.
- Regularly review and update deployment configurations for security.

Thank you for helping keep Codomyrmex and the CI/CD Automation module secure.


## Navigation Links

- **Parent**: [Project Overview](../README.md)
- **Module Index**: [All Agents](../../AGENTS.md)
- **Documentation**: [Reference Guides](../../../docs/README.md)
- **Home**: [Root README](../../../README.md)

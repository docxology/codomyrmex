# Git Operations - MCP Tool Specification

This document specifies the Model Context Protocol (MCP) tools defined in [`src/codomyrmex/git_operations/mcp_tools.py`](../../../src/codomyrmex/git_operations/mcp_tools.py) (`@mcp_tool(category="git_operations")`) and the additional `@mcp_tool`-decorated command functions in `src/codomyrmex/git_operations/core/commands/`. Registered tool names are namespaced with `codomyrmex.`.

## General Considerations

- **Wrapper convention (`mcp_tools.py`)**: Every tool in `mcp_tools.py` returns a dictionary containing `"status": "success"` plus tool-specific keys on success, or `{"status": "error", "message": "<error>"}` on exception.
- **Core command tools (`core/commands/`)**: Nine additional `@mcp_tool`-decorated functions in `core/commands/` return native Python values (`bool`, `str`, `str | None`, or `list[dict[str, str]]`) directly.

## Tool Summary (`mcp_tools.py`)

| Tool | Parameters | Success Keys |
| :--- | :--- | :--- |
| `git_check_availability` | none | `status`, `git_available` |
| `git_is_repo` | `path: str` | `status`, `is_git_repository`, `path` |
| `git_repo_status` | `path: str = "."` | `status`, `git_status` |
| `git_current_branch` | `path: str = "."` | `status`, `branch` |
| `git_diff` | `path: str = "."`, `staged: bool = False` | `status`, `diff` |
| `git_log` | `path: str = "."`, `max_count: int = 10` | `status`, `commits` |
| `git_init` | `path: str` | `status`, `initialized`, `path`, `result` |
| `git_clone` | `url: str`, `path: str`, `branch: str or None = None` | `status`, `cloned`, `result` |
| `git_commit` | `path: str`, `message: str`, `files: list[str] or None = None` | `status`, `committed`, `result` |
| `git_create_branch` | `path: str`, `branch_name: str` | `status`, `branch`, `result` |
| `git_switch_branch` | `path: str`, `branch_name: str` | `status`, `branch`, `result` |
| `git_list_branches` | `path: str = "."` | `status`, `branches`, `count` |
| `git_pull` | `path: str = "."`, `remote: str = "origin"` | `status`, `pulled`, `result` |
| `git_push` | `path: str = "."`, `remote: str = "origin"` | `status`, `pushed`, `result` |
| `git_delete_branch` | `path: str`, `branch_name: str`, `force: bool = False` | `status`, `branch`, `deleted` |
| `git_merge` | `path: str`, `source_branch: str`, `target_branch: str or None = None` | `status`, `merged`, `source`, `target` |
| `git_rebase` | `path: str`, `target_branch: str` | `status`, `rebased`, `target` |
| `git_cherry_pick` | `path: str`, `commit_sha: str` | `status`, `cherry_picked`, `commit` |
| `git_revert` | `path: str`, `commit_sha: str` | `status`, `reverted`, `commit` |
| `git_reset` | `path: str`, `mode: str = "mixed"`, `target: str = "HEAD"` | `status`, `reset`, `mode`, `target` |
| `git_amend` | `path: str`, `message: str or None = None` | `status`, `amended_sha` |
| `git_stash` | `path: str = "."`, `message: str or None = None` | `status`, `stashed` |
| `git_stash_apply` | `path: str = "."`, `stash_ref: str or None = None` | `status`, `applied` |
| `git_stash_list` | `path: str = "."` | `status`, `stashes`, `count` |
| `git_create_tag` | `path: str`, `tag_name: str`, `message: str or None = None` | `status`, `tag`, `created` |
| `git_list_tags` | `path: str = "."` | `status`, `tags`, `count` |
| `git_fetch` | `path: str = "."`, `remote: str = "origin"` | `status`, `fetched`, `remote` |
| `git_add_remote` | `path: str`, `name: str`, `url: str` | `status`, `added`, `name`, `url` |
| `git_remove_remote` | `path: str`, `name: str` | `status`, `removed`, `name` |
| `git_list_remotes` | `path: str = "."` | `status`, `remotes`, `count` |
| `git_blame` | `path: str`, `file_path: str` | `status`, `blame` |
| `git_commit_details` | `path: str`, `commit_sha: str` | `status`, `commit` |
| `git_get_config` | `path: str`, `key: str`, `global_config: bool = False` | `status`, `key`, `value` |
| `git_set_config` | `path: str`, `key: str`, `value: str`, `global_config: bool = False` | `status`, `key`, `value`, `set` |
| `git_clean` | `path: str`, `force: bool = False`, `directories: bool = False` | `status`, `cleaned` |

## Additional Core Command Tools (`core/commands/`)

| Tool | Source | Parameters | Return Type |
| :--- | :--- | :--- | :--- |
| `get_config` | `core/commands/config.py` | `key: str`, `repository_path: str or None = None`, `global_config: bool = False` | `str or None` |
| `set_config` | `core/commands/config.py` | `key: str`, `value: str`, `repository_path: str or None = None`, `global_config: bool = False` | `bool` |
| `git_add` | `core/commands/status.py` | `file_paths: list[str]`, `repository_path: str or None = None` | `bool` |
| `git_diff_files` | `core/commands/status.py` | `file_path: str or None = None`, `staged: bool = False`, `repository_path: str or None = None` | `str` |
| `git_fetch_changes` | `core/commands/sync.py` | `remote: str = "origin"`, `branch: str or None = None`, `repository_path: str or None = None`, `prune: bool = False` | `bool` |
| `git_log_filtered` | `core/commands/history.py` | `limit: int = 10`, `repository_path: str or None = None`, `since: str or None = None`, `until: str or None = None`, `author: str or None = None`, `branch: str or None = None`, `file_path: str or None = None` | `list[dict[str, str]]` |
| `git_prune_remote` | `core/commands/remote.py` | `remote: str = "origin"`, `repository_path: str or None = None` | `bool` |
| `init_submodules` | `core/commands/submodules.py` | `repository_path: str or None = None` | `bool` |
| `update_submodules` | `core/commands/submodules.py` | `repository_path: str or None = None` | `bool` |

## Tool Reference (`mcp_tools.py`)

### `git_check_availability`

Check if `git` is available on the system. Takes no parameters. Returns `{"status": "success", "git_available": bool}`.

### `git_is_repo`

Check whether `path: str` is a Git repository. Returns `{"status": "success", "is_git_repository": bool, "path": path}`.

### `git_repo_status`

Get repository status for `path: str = "."`. Returns `{"status": "success", "git_status": dict}`.

### `git_current_branch`

Get the current branch name for `path: str = "."`. Returns `{"status": "success", "branch": str}`.

### `git_diff`

Get uncommitted diff for `path: str = "."` (`staged: bool = False`). Returns `{"status": "success", "diff": str}`.

### `git_log`

Get recent commit history for `path: str = "."` (`max_count: int = 10`). Returns `{"status": "success", "commits": list}`.

### `git_init`

Initialize a Git repository at `path: str`. Returns `{"status": "success", "initialized": True, "path": path, "result": bool}`.

### `git_clone`

Clone `url: str` into `path: str` with optional `branch: str | None = None`. Returns `{"status": "success", "cloned": True, "result": bool}`.

### `git_commit`

Stage optional `files: list[str] | None = None` and commit with `message: str` in `path: str`. Returns `{"status": "success", "committed": True, "result": str | None}`.

### `git_create_branch`

Create `branch_name: str` in `path: str`. Returns `{"status": "success", "branch": branch_name, "result": bool}`.

### `git_switch_branch`

Switch to `branch_name: str` in `path: str`. Returns `{"status": "success", "branch": branch_name, "result": bool}`.

### `git_list_branches`

List all local branches in `path: str = "."`. Returns `{"status": "success", "branches": list[str], "count": int}`.

### `git_pull`

Pull changes from `remote: str = "origin"` in `path: str = "."`. Returns `{"status": "success", "pulled": True, "result": bool}`.

### `git_push`

Push commits to `remote: str = "origin"` in `path: str = "."`. Returns `{"status": "success", "pushed": True, "result": bool}`.

### `git_delete_branch`

Delete local `branch_name: str` in `path: str` (`force: bool = False`). Returns `{"status": "success", "branch": branch_name, "deleted": bool}`.

### `git_merge`

Merge `source_branch: str` into `target_branch: str | None = None` in `path: str`. Returns `{"status": "success", "merged": bool, "source": source_branch, "target": target_branch}`.

### `git_rebase`

Rebase the current branch onto `target_branch: str` in `path: str`. Returns `{"status": "success", "rebased": bool, "target": target_branch}`.

### `git_cherry_pick`

Cherry-pick `commit_sha: str` onto the current branch in `path: str`. Returns `{"status": "success", "cherry_picked": bool, "commit": commit_sha}`.

### `git_revert`

Revert `commit_sha: str` by creating an inverse commit in `path: str`. Returns `{"status": "success", "reverted": bool, "commit": commit_sha}`.

### `git_reset`

Reset `path: str` using `mode: str = "mixed"` (`"soft"`, `"mixed"`, or `"hard"`) to `target: str = "HEAD"`. Returns `{"status": "success", "reset": bool, "mode": mode, "target": target}`.

### `git_amend`

Amend the latest commit in `path: str` with optional `message: str | None = None`. Returns `{"status": "success", "amended_sha": str | None}`.

### `git_stash`

Stash uncommitted changes in `path: str = "."` with optional `message: str | None = None`. Returns `{"status": "success", "stashed": bool}`.

### `git_stash_apply`

Apply a stash entry (`stash_ref: str | None = None`) in `path: str = "."`. Returns `{"status": "success", "applied": bool}`.

### `git_stash_list`

List stash entries in `path: str = "."`. Returns `{"status": "success", "stashes": list[dict[str, str]], "count": int}`.

### `git_create_tag`

Create a lightweight or annotated tag `tag_name: str` (`message: str | None = None`) in `path: str`. Returns `{"status": "success", "tag": tag_name, "created": bool}`.

### `git_list_tags`

List tags in `path: str = "."`. Returns `{"status": "success", "tags": list[str], "count": int}`.

### `git_fetch`

Fetch changes from `remote: str = "origin"` in `path: str = "."`. Returns `{"status": "success", "fetched": bool, "remote": remote}`.

### `git_add_remote`

Add remote `name: str` with `url: str` in `path: str`. Returns `{"status": "success", "added": bool, "name": name, "url": url}`.

### `git_remove_remote`

Remove remote `name: str` in `path: str`. Returns `{"status": "success", "removed": bool, "name": name}`.

### `git_list_remotes`

List configured remotes in `path: str = "."`. Returns `{"status": "success", "remotes": list[dict[str, str]], "count": int}`.

### `git_blame`

Show `git blame` attribution for `file_path: str` in `path: str`. Returns `{"status": "success", "blame": str}`.

### `git_commit_details`

Get detailed metadata for `commit_sha: str` in `path: str`. Returns `{"status": "success", "commit": dict}`.

### `git_get_config`

Read Git config `key: str` in `path: str` (`global_config: bool = False`). Returns `{"status": "success", "key": key, "value": str | None}`.

### `git_set_config`

Set Git config `key: str` to `value: str` in `path: str` (`global_config: bool = False`). Returns `{"status": "success", "key": key, "value": value, "set": bool}`.

### `git_clean`

Irreversibly remove untracked files in `path: str` (`force: bool = False`, `directories: bool = False`). Returns `{"status": "success", "cleaned": bool}`.

## Tool Reference (`core/commands/`)

### `get_config`

Read Git configuration `key: str` (`repository_path: str | None = None`, `global_config: bool = False`) in `core/commands/config.py`. Returns `str | None`.

### `set_config`

Set Git configuration `key: str` to `value: str` (`repository_path: str | None = None`, `global_config: bool = False`) in `core/commands/config.py`. Returns `bool`.

### `git_add`

Stage `file_paths: list[str]` (`repository_path: str | None = None`) via `add_files` in `core/commands/status.py`. Returns `bool`.

### `git_diff_files`

Get diff for `file_path: str | None = None` (`staged: bool = False`, `repository_path: str | None = None`) via `get_diff_files` in `core/commands/status.py`. Returns `str`.

### `git_fetch_changes`

Fetch changes from `remote: str = "origin"` (`branch: str | None = None`, `repository_path: str | None = None`, `prune: bool = False`) via `fetch_changes` in `core/commands/sync.py`. Returns `bool`.

### `git_log_filtered`

Get filtered commit history (`limit: int = 10`, `repository_path: str | None = None`, `since: str | None = None`, `until: str | None = None`, `author: str | None = None`, `branch: str | None = None`, `file_path: str | None = None`) via `get_commit_history_filtered` in `core/commands/history.py`. Returns `list[dict[str, str]]`.

### `git_prune_remote`

Prune stale remote tracking branches for `remote: str = "origin"` (`repository_path: str | None = None`) via `prune_remote` in `core/commands/remote.py`. Returns `bool`.

### `init_submodules`

Initialize and update Git submodules (`repository_path: str | None = None`) in `core/commands/submodules.py`. Returns `bool`.

### `update_submodules`

Update Git submodules to their latest commits (`repository_path: str | None = None`) in `core/commands/submodules.py`. Returns `bool`.

## Security Considerations (All Tools)

- **Path Validation**: Repository paths should be validated to prevent directory traversal.
- **Credential Handling**: Git credentials are managed by the system's git credential helper; never stored in tool responses.
- **Destructive Operations**: `git_clean`, `git_reset` (`mode="hard"`), and `git_delete_branch` (`force=True`) can discard uncommitted or unmerged work.
- **Remote Operations**: `git_push`, `git_pull`, `git_fetch`, `git_fetch_changes`, `git_prune_remote`, `git_clone`, `init_submodules`, and `update_submodules` perform network operations.

## Source

See the source specification at [`src/codomyrmex/git_operations/MCP_TOOL_SPECIFICATION.md`](../../../src/codomyrmex/git_operations/MCP_TOOL_SPECIFICATION.md).

## Navigation Links

- **Parent**: [Project Overview](../README.md)
- **Module Index**: [All Agents](../../AGENTS.md)
- **Documentation**: [Reference Guides](../../../docs/README.md)
- **Home**: [Root README](../../../README.md)

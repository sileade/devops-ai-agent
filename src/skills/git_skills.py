"""
Git skills for DevOps AI Agent.
"""

import subprocess
from typing import Any
from pathlib import Path

from .base import BaseSkill, SkillResult


class GitLogSkill(BaseSkill):
    """Skill to get git commit history."""
    
    name = "git_log"
    description = "Get recent git commit history from a repository."
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "repo_path": {
                    "type": "string",
                    "description": "Path to the git repository"
                },
                "num_commits": {
                    "type": "integer",
                    "description": "Number of commits to retrieve",
                    "default": 10
                },
                "branch": {
                    "type": "string",
                    "description": "Branch name (optional)"
                }
            },
            "required": ["repo_path"]
        }
    
    async def execute(
        self,
        repo_path: str,
        num_commits: int = 10,
        branch: str | None = None,
        **kwargs: Any
    ) -> SkillResult:
        try:
            path = Path(repo_path).expanduser()
            
            if not path.exists():
                return SkillResult(
                    success=False,
                    error=f"Repository path does not exist: {repo_path}"
                )
            
            cmd = [
                "git", "-C", str(path), "log",
                f"-{num_commits}",
                "--pretty=format:%H|%an|%ae|%ad|%s",
                "--date=iso"
            ]
            
            if branch:
                cmd.append(branch)
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode != 0:
                return SkillResult(
                    success=False,
                    error=f"Git error: {result.stderr}"
                )
            
            commits = []
            for line in result.stdout.strip().split("\n"):
                if line:
                    parts = line.split("|")
                    if len(parts) >= 5:
                        commits.append({
                            "hash": parts[0],
                            "author_name": parts[1],
                            "author_email": parts[2],
                            "date": parts[3],
                            "message": parts[4]
                        })
            
            return SkillResult(
                success=True,
                output=commits,
                metadata={
                    "repo_path": str(path),
                    "num_commits": len(commits)
                }
            )
            
        except subprocess.TimeoutExpired:
            return SkillResult(
                success=False,
                error="Git command timed out"
            )
        except Exception as e:
            return SkillResult(
                success=False,
                error=f"Error executing git command: {str(e)}"
            )


class GitDiffSkill(BaseSkill):
    """Skill to get git diff between commits or branches."""
    
    name = "git_diff"
    description = "Get diff between two commits, branches, or show uncommitted changes."
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "repo_path": {
                    "type": "string",
                    "description": "Path to the git repository"
                },
                "from_ref": {
                    "type": "string",
                    "description": "Starting reference (commit hash or branch)"
                },
                "to_ref": {
                    "type": "string",
                    "description": "Ending reference (commit hash or branch)",
                    "default": "HEAD"
                },
                "file_path": {
                    "type": "string",
                    "description": "Specific file to diff (optional)"
                }
            },
            "required": ["repo_path"]
        }
    
    async def execute(
        self,
        repo_path: str,
        from_ref: str | None = None,
        to_ref: str = "HEAD",
        file_path: str | None = None,
        **kwargs: Any
    ) -> SkillResult:
        try:
            path = Path(repo_path).expanduser()
            
            if not path.exists():
                return SkillResult(
                    success=False,
                    error=f"Repository path does not exist: {repo_path}"
                )
            
            cmd = ["git", "-C", str(path), "diff", "--stat"]
            
            if from_ref:
                cmd.append(f"{from_ref}..{to_ref}")
            
            if file_path:
                cmd.extend(["--", file_path])
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode != 0:
                return SkillResult(
                    success=False,
                    error=f"Git error: {result.stderr}"
                )
            
            return SkillResult(
                success=True,
                output=result.stdout,
                metadata={
                    "repo_path": str(path),
                    "from_ref": from_ref,
                    "to_ref": to_ref
                }
            )
            
        except subprocess.TimeoutExpired:
            return SkillResult(
                success=False,
                error="Git command timed out"
            )
        except Exception as e:
            return SkillResult(
                success=False,
                error=f"Error executing git command: {str(e)}"
            )


class GitCheckoutSkill(BaseSkill):
    """Skill to checkout a git branch."""
    
    name = "git_checkout"
    description = "Checkout a git branch or commit."
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "repo_path": {
                    "type": "string",
                    "description": "Path to the git repository"
                },
                "ref": {
                    "type": "string",
                    "description": "Branch name or commit hash to checkout"
                },
                "create": {
                    "type": "boolean",
                    "description": "Create new branch if it doesn't exist",
                    "default": False
                }
            },
            "required": ["repo_path", "ref"]
        }
    
    async def execute(
        self,
        repo_path: str,
        ref: str,
        create: bool = False,
        **kwargs: Any
    ) -> SkillResult:
        try:
            path = Path(repo_path).expanduser()
            
            if not path.exists():
                return SkillResult(
                    success=False,
                    error=f"Repository path does not exist: {repo_path}"
                )
            
            cmd = ["git", "-C", str(path), "checkout"]
            
            if create:
                cmd.append("-b")
            
            cmd.append(ref)
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode != 0:
                return SkillResult(
                    success=False,
                    error=f"Git error: {result.stderr}"
                )
            
            return SkillResult(
                success=True,
                output=f"Successfully checked out {ref}",
                metadata={
                    "repo_path": str(path),
                    "ref": ref,
                    "created": create
                }
            )
            
        except subprocess.TimeoutExpired:
            return SkillResult(
                success=False,
                error="Git command timed out"
            )
        except Exception as e:
            return SkillResult(
                success=False,
                error=f"Error executing git command: {str(e)}"
            )

"""Named worker roots (jobs, cache, staging, runners, projects) next to the checked `Roots`.

`safepath.Roots` is an unnamed tuple of resolved folders, and `ensure_dir` only accepts
paths spelled under those resolved folders. The worker needs to know which root is which,
so `NodePaths` keeps both: the checked `Roots` and each named root resolved the same way.
It also owns the job folder layout from docs/interfaces-m1.md (Filesystem layout).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from mulebox.common.config_reader import NAME_RE
from mulebox.common.ids import is_valid_id
from mulebox.common.safepath import Roots, UnsafePath


def projects_root(roots: dict[str, str]) -> str | None:
    """The projects' root; beside `jobs` on a machine set up before there were project homes."""
    if "projects" in roots or "jobs" not in roots:
        return roots.get("projects")
    return str(Path(roots["jobs"]).parent / "projects")


@dataclass(frozen=True)
class NodePaths:
    roots: Roots
    jobs: Path
    cache: Path
    staging: Path
    runners: Path
    projects: Path

    @classmethod
    def from_config(cls, roots: dict[str, str]) -> NodePaths:
        """Build from NodeConfig.roots; every root is checked by `Roots.from_config`."""
        if "projects" not in roots:  # a machine set up before there were project homes
            roots = {**roots, "projects": projects_root(roots)}
            os.makedirs(roots["projects"], exist_ok=True)
        checked = Roots.from_config(roots)
        named = {key: Path(os.path.realpath(roots[key])) for key in
                 ("jobs", "cache", "staging", "runners", "projects")}
        return cls(roots=checked, **named)

    def project_home(self, project: str) -> Path:
        return self.projects / _project_name(project)

    def project_dir(self, project: str) -> Path:
        return self.jobs / _project_name(project)

    def job_dir(self, project: str, job_id: str) -> Path:
        if not is_valid_id(job_id, "job"):
            raise UnsafePath(f"job id {job_id!r} is not a valid mulebox job id")
        return self.project_dir(project) / job_id

    def is_safe_job(self, project: str, job_id: str) -> bool:
        try:
            self.job_dir(project, job_id)
        except UnsafePath:
            return False
        return True

    def browsers_dir(self) -> Path:
        return self.cache / "playwright"

    def toolchains_dir(self) -> Path:
        return self.cache / "toolchains"

    def packages_dir(self, project: str) -> Path:
        return self.cache / "packages" / _project_name(project)

    def package_cache(self, project: str, tool: str) -> Path:
        return self.packages_dir(project) / tool


def _project_name(project: str) -> str:
    if not isinstance(project, str) or not NAME_RE.fullmatch(project):
        raise UnsafePath(f"project name {project!r} is not a safe folder name")
    return project

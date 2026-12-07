"""Install project dependencies into a newly created local virtual environment.

By default, the script recreates an existing target environment and installs a
built wheel. With --no-overwrite, an existing target causes an error instead.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from venv_tools import VenvEnvironment

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    """Parse CLI arguments and run the dependency installation workflow.

    Returns:
        int: Zero on success, non-zero on failure.
    """
    # Python Parser for CLI arguments
    parser = argparse.ArgumentParser(
        description="Create a local virtual environment from pyproject.toml."
    )
    parser.add_argument(
        "--venv",
        type=Path, # python type for argparse
        default=PROJECT_ROOT / ".venv", # default-value for arg
        help="Path to the local virtual environment to create.", # instruction
    )
    parser.add_argument(
        "--no-overwrite",
        action="store_false",
        dest="overwrite",
        help="Fail if the virtual environment directory already exists.",
    )
    arguments = parser.parse_args()

    try:
        install_dependencies(PROJECT_ROOT, arguments.venv, arguments.overwrite)
    except FileNotFoundError as error:
        print(f"Dependency installation failed: {error}", file=sys.stderr)
        return 1

    print(f"Installed {PROJECT_ROOT} into {arguments.venv}")
    return 0


## Dependency installation (read create venv, install dependecies)
def install_dependencies(project_root: Path, venv_dir: Path, overwrite: bool = False) -> None:
    """Create the virtual environment and install dependencies from pyproject.toml.

    Args:
        project_root (Path): Path to the repository root containing pyproject.toml.
        venv_dir (Path): Target virtual environment directory.
        overwrite (bool): If True, recreate the venv even if it exists.

    Raises:
        FileNotFoundError: Raised when pyproject.toml does not exist.
        VenvEnvironment.DirectoryExistsError: If the venv exists and overwrite is False.
    """
    project_file = project_root / "pyproject.toml"
    if not project_file.exists():
        raise FileNotFoundError(f"Project metadata file not found: {project_file}")
    
    # Create virtual environment (automatically initialized)
    venv = VenvEnvironment(venv_dir, overwrite=overwrite)

    # Build and install project as wheel to keep source directory clean.
    # Using a wheel avoids creating .egg-info metadata in the source root.
    venv.run_command("-m", "pip", "install", "build")  # Install build backend
    venv.run_command("-m", "build", "--wheel", str(project_root))  # Build wheel in dist/
    # Install the built wheel into the venv (first .whl found in dist/)
    venv.run_command("-m", "pip", "install", str(list((project_root / "dist").glob("*.whl"))[0]))

if __name__ == "__main__":
    raise SystemExit(main())
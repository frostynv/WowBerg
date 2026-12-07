"""Virtual environment creation and management.

This module provides tools to create and manage Python virtual environments with
cross-platform support. It handles:
- Creating venvs from the current Python interpreter
- Managing venv lifecycle (creation, recreation, cleanup)
- Running commands within a specific venv using its Python interpreter
- Platform-specific executable path resolution (Windows vs Unix)

The VenvEnvironment class encapsulates a virtual environment and provides a simple
interface to run Python commands (pip, modules, etc.) within that venv.

Usage:
    from venv_tools import VenvEnvironment
    from pathlib import Path

    # Create and automatically initialize a venv
    venv = VenvEnvironment(Path(".venv"))
    
    # Run pip commands in the venv
    venv.run_command("-m", "pip", "install", "package")
    venv.run_command("-m", "pip", "install", "-e", ".")

    # Raise DirectoryExistsError if the venv already exists
    venv = VenvEnvironment(Path(".venv"), overwrite=False)

Classes:
    VenvEnvironment: Manages a Python virtual environment.
    DirectoryExistsError: Raised when venv directory exists and overwrite=False.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Optional

from python_tools import PythonTools


class VenvEnvironment:
    """Manages the creation and execution of commands within a Python virtual environment.
    
    This class handles all aspects of venv management:
    - Creates a new venv in the specified directory using the current Python interpreter
    - Optionally recreates the venv if it already exists (controlled by overwrite parameter)
    - Provides a clean interface to run commands (pip, -m modules, etc.) within the venv
    - Handles cross-platform differences (Windows Scripts/ vs Unix bin/)
    
    The venv is fully initialized and ready to use immediately after instantiation.

    Contract:
    - Create a new environment or recreate an existing one when overwrite is true.
    - Raise DirectoryExistsError when the target exists and overwrite is false.

    Methods:
    - __init__(self, venv_dir, overwrite): create and initialize the environment.
    - get_executable(self): resolve the environment's Python executable.
    - run_command(self, *args): execute a command using that Python.
    
    Attributes:
        venv_dir (Path): Path to the virtual environment directory.
        python (PythonTools): Tool for running commands in this venv's Python interpreter.
    
    Example:
        venv = VenvEnvironment(Path(".venv"))
        venv.run_command("-m", "pip", "install", "requests")
    """
            
    def __init__(self, venv_dir: Path, overwrite: bool = True):
        """Initialize the virtual environment manager and create the venv.

        Args:
            venv_dir (Path): Path to the virtual environment directory.
            overwrite (bool): If True, recreate the venv even if it exists.
        
        Raises:
            DirectoryExistsError: If venv exists and overwrite is False.
        """
        self.venv_dir = venv_dir
        
        # Check if venv exists and overwrite is False
        if not overwrite and self.venv_dir.exists():
            raise self.DirectoryExistsError()

        # Remove existing venv directory if it exists
        if self.venv_dir.exists():
            shutil.rmtree(self.venv_dir)
        
        # Create venv using host Python
        python = PythonTools(Path(sys.executable))
        python.run_command("-m", "venv", str(self.venv_dir))
        
        # Store venv's Python tools for future commands
        self.python = PythonTools(self.get_executable())
        
        # Upgrade pip to latest version
        self.python.run_command("-m", "pip", "install", "--upgrade", "pip")
        
    
    def get_executable(self) -> Path:
        """Return the Python executable path for the virtual environment.

        Returns:
            Path: Python executable path for the virtual environment.
        """
        
        if sys.platform == "win32":
            return self.venv_dir / "Scripts" / "python.exe"
        
        if sys.platform in ("linux", "darwin"):
            return self.venv_dir / "bin" / "python"

    def run_command(self, *args: str) -> bool:
        """Run a command using this venv's Python interpreter.

        Args:
            *args: Arguments to pass to the Python executable.

        Returns:
            bool: True on success.

        Raises:
            subprocess.CalledProcessError: If the command fails.
        """
        return self.python.run_command(*args)

    class DirectoryExistsError(RuntimeError):
        """Represent a refused overwrite of an existing environment.

        Contract:
        - Raised when the target exists and overwrite is False.

        Methods:
        - __init__(self, message, description): initialize the error message.
        """
        MESSAGE = "Virtual environment directory already exists."
        
        def __init__(
            self,
            message: Optional[str] = MESSAGE,
            description: Optional[str] = None,
        ):
            """Initialize the error message.

            Args:
                message: Error message.
                description: Accepted but not used.
            """
            super().__init__(message)

"""Python interpreter management for running commands in specific Python environments.

This module provides utilities to execute Python commands in a specific Python interpreter
environment. It abstracts away the differences between operating systems and simplifies
running subprocess commands with proper error handling.

Usage:
    from python_tools import PythonTools
    from pathlib import Path

    # Use the current Python interpreter
    tools = PythonTools()
    tools.run_command("-m", "pip", "install", "package")

    # Use a specific Python executable
    venv_python = PythonTools(Path("/path/to/venv/bin/python"))
    venv_python.run_command("-m", "pip", "list")

Classes:
    PythonTools: Manages command execution in a Python environment.
"""

import subprocess
import sys
from pathlib import Path


DEFAULT_PYTHON_EXECUTABLE = Path(sys.executable)

class PythonTools:
    """Executes Python commands in a specific Python interpreter environment.
    
    This class abstracts subprocess command execution for a given Python interpreter,
    handling error reporting and cross-platform compatibility. It simplifies running
    pip commands, Python modules (-m), and other Python-based operations.
    
    The command execution is fully qualified—the Python executable path is always
    prepended, so the caller only needs to provide the arguments (e.g., "-m pip install").

    Contract:
    - Run each command with the configured Python executable.
    - Propagate subprocess failures to the caller.

    Methods:
    - __init__(self, python_executable): select the Python executable.
    - run_command(self, *args): execute arguments using that executable.
    
    Attributes:
        python_executable (Path): Path to the Python executable to use.
    
    Example:
        # Run pip in the current Python
        tools = PythonTools()
        tools.run_command("-m", "pip", "install", "--upgrade", "pip")
        
        # Run pip in a venv
        venv_python = PythonTools(Path(".venv/bin/python"))
        venv_python.run_command("-m", "pip", "list")
    """

    def __init__(self, python_executable: Path | None = None):
        """Initialize the PythonTools with the specified Python executable.
        
        Args:
            python_executable (Path | None): Path to the python.exe executable. If None, uses the default Python executable.
        """
        self.python_executable = python_executable or DEFAULT_PYTHON_EXECUTABLE
        
        
    def run_command(self, *args: str) -> bool:
        """Run a Python command using this environment's interpreter.

        Args:
            *args: Arguments to pass to the Python executable (e.g., "-m", "pip", "install").

        Returns:
            bool: True on success.

        Raises:
            subprocess.CalledProcessError: If the command fails.
        """
        command = [str(self.python_executable)] + list(args)
        try:
            subprocess.run(command, check=True)
            return True
        except subprocess.CalledProcessError as error:
            print(f"Command failed: {error}", file=sys.stderr)
            raise
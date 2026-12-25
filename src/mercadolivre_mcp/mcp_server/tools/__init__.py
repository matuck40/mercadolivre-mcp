"""Tool registry: ``TOOLS`` maps each tool name to its definition."""

from .read import READ_TOOLS
from .tool import Tool, validate_arguments
from .write import WRITE_TOOLS

TOOLS: dict[str, Tool] = {}

for _tool in (*READ_TOOLS, *WRITE_TOOLS):
    TOOLS[_tool.name] = _tool

__all__ = ["TOOLS", "Tool", "validate_arguments"]

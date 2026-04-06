"""
JARVIS Task — File & Folder Operations
────────────────────────────────────────
Handles: open, move, copy, delete, rename files & folders;
         list directory contents; archive / organise files
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)

# Default directories referenced by name
_NAMED_DIRS: dict[str, Path] = {
    "desktop": Path.home() / "Desktop",
    "downloads": Path.home() / "Downloads",
    "documents": Path.home() / "Documents",
    "pictures": Path.home() / "Pictures",
    "music": Path.home() / "Music",
    "videos": Path.home() / "Videos",
}


# ────────────────────────────────────────────────────────────────────────────

def handle(command: str) -> str:
    """
    Route a file/folder command to the appropriate sub-handler.

    Args:
        command: Raw transcript text.

    Returns:
        Human-readable result string.
    """
    cmd = command.lower()

    if re.search(r"\b(open|show)\s+file\b", cmd):
        return _open_file(command)
    if re.search(r"\bmove\s+(file|folder)\b", cmd):
        return _move_item(command)
    if re.search(r"\bcopy\s+(file|folder)\b", cmd):
        return _copy_item(command)
    if re.search(r"\bdelete\s+(file|folder)\b", cmd):
        return _delete_item(command)
    if re.search(r"\brename\s+(file|folder)\b", cmd):
        return _rename_item(command)
    if re.search(r"\bcreate\s+folder\b", cmd):
        return _create_folder(command)
    if re.search(r"\blist\s+(files?|folders?|directory|contents?)\b", cmd):
        return _list_dir(command)
    if re.search(r"\b(archive|organis[ez]e)\s+files?\b", cmd):
        return _archive_downloads(command)

    return "I didn't recognise which file operation you wanted."


# ── Sub-handlers ─────────────────────────────────────────────────────────────

def _open_file(command: str) -> str:
    """
    Open a file with its default application.
    Extracts a path or filename from the command.

    Args:
        command: Full command string.

    Returns:
        Result message.
    """
    path = _extract_path(command)
    if not path:
        return "Please specify a file path to open."
    resolved = _resolve_path(path)
    if not resolved.exists():
        return f"File not found: {resolved}"
    try:
        if sys.platform == "win32":
            os.startfile(str(resolved))      # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(resolved)])
        else:
            subprocess.Popen(["xdg-open", str(resolved)])
        return f"Opening '{resolved.name}'."
    except Exception as exc:
        log.error("Open file error: %s", exc)
        return f"Could not open '{resolved}': {exc}"


def _move_item(command: str) -> str:
    """
    Move a file or folder from one location to another.

    Expected command format:
        "move file <source> to <destination>"

    Args:
        command: Full command string.

    Returns:
        Result message.
    """
    src, dst = _extract_src_dst(command)
    if not src or not dst:
        return (
            "Please specify source and destination. "
            "Example: 'move file report.pdf to Documents'."
        )
    src_path = _resolve_path(src)
    dst_path = _resolve_path(dst)
    if not src_path.exists():
        return f"Source not found: {src_path}"
    try:
        shutil.move(str(src_path), str(dst_path))
        return f"Moved '{src_path.name}' → '{dst_path}'."
    except Exception as exc:
        log.error("Move error: %s", exc)
        return f"Could not move: {exc}"


def _copy_item(command: str) -> str:
    """
    Copy a file or folder.

    Args:
        command: Full command string.

    Returns:
        Result message.
    """
    src, dst = _extract_src_dst(command)
    if not src or not dst:
        return "Please specify source and destination for the copy operation."
    src_path = _resolve_path(src)
    dst_path = _resolve_path(dst)
    if not src_path.exists():
        return f"Source not found: {src_path}"
    try:
        if src_path.is_dir():
            shutil.copytree(str(src_path), str(dst_path / src_path.name))
        else:
            shutil.copy2(str(src_path), str(dst_path))
        return f"Copied '{src_path.name}' → '{dst_path}'."
    except Exception as exc:
        log.error("Copy error: %s", exc)
        return f"Could not copy: {exc}"


def _delete_item(command: str) -> str:
    """
    Delete a file or folder.  For safety, only deletes if the path
    resolves to somewhere inside the user's home directory.

    Args:
        command: Full command string.

    Returns:
        Result message.
    """
    path_str = _extract_path(command)
    if not path_str:
        return "Please specify a file or folder to delete."
    target = _resolve_path(path_str)

    # Safety: refuse to delete outside home directory
    try:
        target.relative_to(Path.home())
    except ValueError:
        return f"Safety check: will not delete outside your home directory ({target})."

    if not target.exists():
        return f"Not found: {target}"
    try:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return f"Deleted '{target}'."
    except Exception as exc:
        log.error("Delete error: %s", exc)
        return f"Could not delete '{target}': {exc}"


def _rename_item(command: str) -> str:
    """
    Rename a file or folder.
    Extracts "rename <old> to <new>" pattern.

    Args:
        command: Full command string.

    Returns:
        Result message.
    """
    match = re.search(
        r"rename\s+(?:file\s+|folder\s+)?(.+?)\s+to\s+(.+)",
        command,
        re.IGNORECASE,
    )
    if not match:
        return "Please say 'rename file <old name> to <new name>'."

    old_name = match.group(1).strip()
    new_name = match.group(2).strip()
    old_path = _resolve_path(old_name)
    new_path = old_path.parent / new_name

    if not old_path.exists():
        return f"'{old_path}' does not exist."
    try:
        old_path.rename(new_path)
        return f"Renamed '{old_path.name}' → '{new_name}'."
    except Exception as exc:
        log.error("Rename error: %s", exc)
        return f"Could not rename: {exc}"


def _create_folder(command: str) -> str:
    """
    Create a new folder.
    Extracts the folder name after "create folder".

    Args:
        command: Full command string.

    Returns:
        Result message.
    """
    match = re.search(r"create\s+folder\s+(.+)", command, re.IGNORECASE)
    if not match:
        return "Please say 'create folder <name>'."
    name = match.group(1).strip().strip('"').strip("'")
    path = Path.home() / "Desktop" / name
    try:
        path.mkdir(parents=True, exist_ok=True)
        return f"Created folder '{path}'."
    except Exception as exc:
        log.error("Create folder error: %s", exc)
        return f"Could not create folder: {exc}"


def _list_dir(command: str) -> str:
    """
    List the contents of a named or specified directory.

    Args:
        command: Full command string.

    Returns:
        Directory listing or error message.
    """
    # Check for named directories first
    cmd_lower = command.lower()
    target: Path | None = None
    for name, path in _NAMED_DIRS.items():
        if name in cmd_lower:
            target = path
            break

    if target is None:
        path_str = _extract_path(command)
        target = _resolve_path(path_str) if path_str else Path.cwd()

    if not target.exists():
        return f"Directory not found: {target}"

    try:
        items = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        if not items:
            return f"'{target}' is empty."
        lines = [f"Contents of '{target}':"]
        for item in items[:30]:  # Cap at 30 entries for readability
            icon = "📁" if item.is_dir() else "📄"
            lines.append(f"  {icon} {item.name}")
        if len(items) > 30:
            lines.append(f"  … and {len(items) - 30} more.")
        return "\n".join(lines)
    except PermissionError:
        return f"Access denied: '{target}'."


def _archive_downloads(command: str) -> str:
    """
    Move all files in the Downloads folder into a subfolder named 'Archive'
    (or a custom name extracted from the command).

    Args:
        command: Full command string.

    Returns:
        Result message.
    """
    # Allow custom folder name: "move all files in Downloads to Archive"
    match = re.search(r"\bto\s+(?:a\s+folder\s+(?:named?|called?)\s+)?['\"]?([a-zA-Z0-9_ \-]+)['\"]?", command, re.IGNORECASE)
    archive_name = match.group(1).strip() if match else "Archive"

    downloads = _NAMED_DIRS["downloads"]
    if not downloads.exists():
        return "Downloads folder not found."

    archive = downloads / archive_name
    archive.mkdir(parents=True, exist_ok=True)

    moved = 0
    errors = 0
    for item in downloads.iterdir():
        if item.is_file():
            try:
                shutil.move(str(item), str(archive / item.name))
                moved += 1
            except Exception as exc:
                log.error("Archive move error for %s: %s", item, exc)
                errors += 1

    return (
        f"Moved {moved} file(s) to '{archive}'."
        + (f" ({errors} error(s))." if errors else "")
    )


# ── Path extraction helpers ───────────────────────────────────────────────────

def _extract_path(command: str) -> str:
    """
    Pull a file path or name from a command string.
    Looks for quoted paths first, then the last token.

    Args:
        command: Command text.

    Returns:
        Extracted path string, or empty string.
    """
    # Quoted path: "open file 'C:\\Users\\...' "
    m = re.search(r'["\']([^"\']+)["\']', command)
    if m:
        return m.group(1)
    # Last word that looks like a file name
    tokens = command.strip().split()
    if tokens:
        return tokens[-1]
    return ""


def _extract_src_dst(command: str) -> tuple[str, str]:
    """
    Extract (source, destination) from commands like
    "move file <src> to <dst>".

    Args:
        command: Command text.

    Returns:
        (source, destination) strings — empty if not found.
    """
    m = re.search(
        r"(?:move|copy)\s+(?:file\s+|folder\s+)?(.+?)\s+to\s+(.+)",
        command,
        re.IGNORECASE,
    )
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "", ""


def _resolve_path(raw: str) -> Path:
    """
    Resolve a raw path string to an absolute Path.
    Named directories (desktop, downloads …) are expanded first.

    Args:
        raw: Raw string from command parsing.

    Returns:
        Absolute Path object.
    """
    lower = raw.lower().strip()
    for name, path in _NAMED_DIRS.items():
        if lower == name:
            return path
    p = Path(raw)
    if p.is_absolute():
        return p
    # Treat as relative to user home
    return Path.home() / raw

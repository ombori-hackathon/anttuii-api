"""Command indexer for scanning and indexing executables from PATH."""

import os
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.command import Command


class CommandIndexer:
    """Scans PATH directories and indexes executables."""

    COMMON_PATHS = [
        "/opt/homebrew/bin",
        "/usr/local/bin",
        "/usr/bin",
        "/bin",
    ]

    def scan_path_directories(self) -> list[tuple[str, str]]:
        """
        Scan PATH directories for executable commands.

        Returns:
            List of (command_name, full_path) tuples
        """
        commands = []
        seen_names = set()

        # Get PATH from environment
        path_env = os.environ.get("PATH", "")
        path_dirs = path_env.split(":") if path_env else []

        # Add common paths that might not be in PATH
        all_dirs = path_dirs + self.COMMON_PATHS

        # Remove duplicates while preserving order
        unique_dirs = []
        seen_dirs = set()
        for dir_path in all_dirs:
            if dir_path and dir_path not in seen_dirs:
                unique_dirs.append(dir_path)
                seen_dirs.add(dir_path)

        # Scan each directory
        for dir_path in unique_dirs:
            path_obj = Path(dir_path)
            if not path_obj.exists() or not path_obj.is_dir():
                continue

            try:
                for entry in path_obj.iterdir():
                    # Check if it's an executable file
                    if entry.is_file() and os.access(entry, os.X_OK):
                        cmd_name = entry.name
                        # Skip if we've already seen this command name (first in PATH wins)
                        if cmd_name not in seen_names:
                            commands.append((cmd_name, str(entry.absolute())))
                            seen_names.add(cmd_name)
            except PermissionError:
                # Skip directories we can't read
                continue

        return commands

    def index_commands(self, db: Session) -> dict[str, int]:
        """
        Index commands into the database.

        Args:
            db: Database session

        Returns:
            Dict with 'created' and 'updated' counts
        """
        commands = self.scan_path_directories()
        created = 0
        updated = 0

        for cmd_name, cmd_path in commands:
            # Check if command already exists
            stmt = select(Command).where(Command.name == cmd_name)
            existing = db.execute(stmt).scalar_one_or_none()

            if existing:
                # Update path and indexed_at if changed
                if existing.path != cmd_path:
                    existing.path = cmd_path
                    existing.indexed_at = datetime.utcnow()
                    updated += 1
            else:
                # Create new command
                new_cmd = Command(
                    name=cmd_name,
                    path=cmd_path,
                    indexed_at=datetime.utcnow(),
                )
                db.add(new_cmd)
                created += 1

        db.commit()

        return {"created": created, "updated": updated}

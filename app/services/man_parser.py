"""Man page parser for extracting command documentation."""

import re
import subprocess
from typing import Optional


class ManParser:
    """Parses man pages to extract command information."""

    def parse_man_page(self, command: str) -> Optional[dict]:
        """
        Parse man page for a command.

        Args:
            command: Command name to parse

        Returns:
            Dict with 'description', 'subcommands', 'options' keys, or None if no man page
        """
        try:
            # Run man command to get the man page text
            result = subprocess.run(
                ["man", "-P", "cat", command],
                capture_output=True,
                text=True,
                timeout=5,
            )

            if result.returncode != 0:
                return None

            man_text = result.stdout

            # Extract description from NAME section
            description = self._extract_description(man_text)

            # Extract subcommands (for commands like git, docker)
            subcommands = self._extract_subcommands(man_text, command)

            # Extract options/flags
            options = self._extract_options(man_text)

            return {
                "description": description,
                "subcommands": subcommands,
                "options": options,
            }

        except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
            return None

    def _extract_description(self, man_text: str) -> Optional[str]:
        """Extract description from NAME section."""
        # Look for NAME section followed by description
        # Typically: "NAME\n    command - description"
        name_match = re.search(
            r"NAME\s+(.+?)\s+[-–—]\s+(.+?)(?:\n\n|\nSYNOPSIS)",
            man_text,
            re.DOTALL | re.IGNORECASE,
        )

        if name_match:
            description = name_match.group(2).strip()
            # Clean up extra whitespace and newlines
            description = re.sub(r"\s+", " ", description)
            return description[:500]  # Limit length

        return None

    def _extract_subcommands(self, man_text: str, command: str) -> list[dict]:
        """Extract subcommands from man page."""
        subcommands = []

        # Look for COMMANDS or SUBCOMMANDS section
        commands_section = re.search(
            r"(?:SUB)?COMMANDS?\s+(.+?)(?:\n[A-Z][A-Z\s]+\n|\Z)",
            man_text,
            re.DOTALL | re.IGNORECASE,
        )

        if not commands_section:
            return subcommands

        section_text = commands_section.group(1)

        # Match patterns like:
        # "   add - Add files"
        # "   commit - Record changes"
        pattern = r"^\s+([a-z][-a-z0-9]+)\s+[-–—]\s+(.+?)$"

        for match in re.finditer(pattern, section_text, re.MULTILINE):
            subcmd_name = match.group(1).strip()
            subcmd_desc = match.group(2).strip()
            # Clean up description
            subcmd_desc = re.sub(r"\s+", " ", subcmd_desc)
            subcommands.append({
                "name": subcmd_name,
                "description": subcmd_desc[:200],  # Limit length
            })

        return subcommands

    def _extract_options(self, man_text: str) -> list[dict]:
        """Extract command options/flags."""
        options = []

        # Look for OPTIONS section
        options_section = re.search(
            r"OPTIONS?\s+(.+?)(?:\n[A-Z][A-Z\s]+\n|\Z)",
            man_text,
            re.DOTALL | re.IGNORECASE,
        )

        if not options_section:
            return options

        section_text = options_section.group(1)

        # Match patterns like:
        # "   -a, --all"
        # "   -m <msg>, --message=<msg>"
        pattern = r"^\s+(-[a-zA-Z]),?\s+(--[a-z][-a-z0-9]+)(?:[,\s]|$)"

        for match in re.finditer(pattern, section_text, re.MULTILINE):
            short_flag = match.group(1).strip()
            long_flag = match.group(2).strip()

            # Try to find description on the same or next lines
            # Look ahead for text after the flags
            start_pos = match.end()
            desc_match = re.search(
                r"[^\n]+",
                section_text[start_pos:start_pos + 200],
            )
            description = desc_match.group(0).strip() if desc_match else None

            # Check if option takes a value (has = or < >)
            takes_value = bool(re.search(r"[=<]", match.group(0)))

            options.append({
                "short_flag": short_flag,
                "long_flag": long_flag,
                "description": description,
                "takes_value": takes_value,
            })

        # Also match long-only options
        long_only_pattern = r"^\s+(--[a-z][-a-z0-9]+)(?:[,\s]|$)"

        for match in re.finditer(long_only_pattern, section_text, re.MULTILINE):
            long_flag = match.group(1).strip()

            # Skip if we already added this as part of a short/long pair
            if any(opt["long_flag"] == long_flag for opt in options):
                continue

            # Try to find description
            start_pos = match.end()
            desc_match = re.search(
                r"[^\n]+",
                section_text[start_pos:start_pos + 200],
            )
            description = desc_match.group(0).strip() if desc_match else None

            takes_value = bool(re.search(r"[=<]", match.group(0)))

            options.append({
                "short_flag": None,
                "long_flag": long_flag,
                "description": description,
                "takes_value": takes_value,
            })

        return options

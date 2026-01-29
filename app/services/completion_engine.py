"""Completion engine for generating command completions."""

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.command import Command, CommandOption, Subcommand
from app.schemas.completion import CompletionItem
from app.services.builtin_completions import get_builtin_subcommands, get_builtin_flags, get_help_completions


class CompletionEngine:
    """Generates command completions based on input."""

    def get_completions(
        self,
        db: Session,
        input: str,
        cursor_position: int,
    ) -> list[CompletionItem]:
        """
        Get completions for the given input.

        Args:
            db: Database session
            input: Current input string
            cursor_position: Cursor position in the input

        Returns:
            List of CompletionItem objects sorted by score
        """
        # Get the text up to cursor position
        text_before_cursor = input[:cursor_position]

        # Parse the input to understand context
        tokens = text_before_cursor.split()

        if not tokens:
            # Empty input - could show popular commands
            return []

        # Get the current token being typed (partial word at cursor)
        current_token = ""
        if text_before_cursor and not text_before_cursor[-1].isspace():
            current_token = tokens[-1] if tokens else ""
            tokens = tokens[:-1]
        else:
            current_token = ""

        # Determine what type of completion to provide
        if not tokens:
            # First token - complete command names
            return self._complete_commands(db, current_token)
        else:
            # After first token - analyze context
            command_name = tokens[0]

            # Find if a subcommand has already been entered
            subcommand_name = self._find_subcommand_in_tokens(command_name, tokens[1:])

            if current_token.startswith("-"):
                # Complete options for the command/subcommand
                return self._complete_options(db, command_name, subcommand_name, current_token)
            elif subcommand_name:
                # A subcommand is already present
                # If user typed something that doesn't start with -, they might want an argument
                # We can't complete arguments like package names yet, so return empty
                # unless they're at the start of typing (empty current_token) - then show available options
                if not current_token:
                    return self._complete_options(db, command_name, subcommand_name, "")
                return []
            else:
                # No subcommand yet - complete subcommands
                return self._complete_subcommands(db, command_name, current_token)

    def _find_subcommand_in_tokens(self, command_name: str, tokens: list[str]) -> str | None:
        """Find if any token is a known subcommand for the command."""
        # Get known subcommands for this command
        known_subcommands = set()

        # From built-in completions
        for subcmd_name, _ in get_builtin_subcommands(command_name):
            known_subcommands.add(subcmd_name)

        # Check each token (skip flags starting with -)
        for token in tokens:
            if not token.startswith("-") and token in known_subcommands:
                return token

        return None

    def _complete_commands(self, db: Session, prefix: str) -> list[CompletionItem]:
        """Complete command names."""
        stmt = select(Command).where(Command.name.like(f"{prefix}%"))
        commands = db.execute(stmt).scalars().all()

        completions = []
        for cmd in commands:
            score = self._calculate_score(cmd.name, prefix)
            completions.append(
                CompletionItem(
                    text=cmd.name,
                    type="command",
                    description=cmd.description,
                    insert_text=cmd.name,
                    score=score,
                )
            )

        return sorted(completions, key=lambda x: (-x.score, x.text))

    def _complete_subcommands(
        self,
        db: Session,
        command_name: str,
        prefix: str,
    ) -> list[CompletionItem]:
        """Complete subcommands for a given command."""
        completions = []
        seen_names = set()

        # First, get built-in subcommands (these are curated and higher quality)
        builtin_subcommands = get_builtin_subcommands(command_name)
        for subcmd_name, description in builtin_subcommands:
            if subcmd_name.startswith(prefix) or not prefix:
                score = self._calculate_score(subcmd_name, prefix)
                # Boost built-in completions slightly
                score = min(score + 0.1, 1.0)
                completions.append(
                    CompletionItem(
                        text=subcmd_name,
                        type="subcommand",
                        description=description,
                        insert_text=subcmd_name,
                        score=score,
                    )
                )
                seen_names.add(subcmd_name)

        # Then, get database subcommands (from man page parsing)
        stmt = (
            select(Command)
            .options(joinedload(Command.subcommands))
            .where(Command.name == command_name)
        )
        command = db.execute(stmt).unique().scalar_one_or_none()

        if command:
            for subcmd in command.subcommands:
                if subcmd.name not in seen_names and (subcmd.name.startswith(prefix) or not prefix):
                    score = self._calculate_score(subcmd.name, prefix)
                    completions.append(
                        CompletionItem(
                            text=subcmd.name,
                            type="subcommand",
                            description=subcmd.description,
                            insert_text=subcmd.name,
                            score=score,
                        )
                    )
                    seen_names.add(subcmd.name)

        # If no built-in or database subcommands, try --help parsing
        if not completions:
            help_subcommands, _ = get_help_completions(command_name)
            for subcmd_name, description in help_subcommands:
                if subcmd_name not in seen_names and (subcmd_name.startswith(prefix) or not prefix):
                    score = self._calculate_score(subcmd_name, prefix)
                    completions.append(
                        CompletionItem(
                            text=subcmd_name,
                            type="subcommand",
                            description=description,
                            insert_text=subcmd_name,
                            score=score,
                        )
                    )
                    seen_names.add(subcmd_name)

        return sorted(completions, key=lambda x: (-x.score, x.text))

    def _complete_options(
        self,
        db: Session,
        command_name: str,
        subcommand_name: str | None,
        prefix: str,
    ) -> list[CompletionItem]:
        """Complete options/flags for a command or subcommand."""
        completions = []
        seen_flags = set()

        # First, get built-in flags
        builtin_flags = get_builtin_flags(command_name)
        for short_flag, long_flag, description in builtin_flags:
            self._add_flag_completion(
                short_flag, long_flag, description, prefix, completions, seen_flags, boost=0.1
            )

        # Then, load command with options from database
        stmt = (
            select(Command)
            .options(
                joinedload(Command.options),
                joinedload(Command.subcommands).joinedload(Subcommand.options),
            )
            .where(Command.name == command_name)
        )
        command = db.execute(stmt).unique().scalar_one_or_none()

        if command:
            # If we have a subcommand, prioritize its options
            if subcommand_name:
                subcommand = next(
                    (sc for sc in command.subcommands if sc.name == subcommand_name),
                    None,
                )
                if subcommand:
                    for option in subcommand.options:
                        self._add_option_completions(option, prefix, completions, seen_flags)

            # Also add command-level options
            for option in command.options:
                self._add_option_completions(option, prefix, completions, seen_flags)

        # If no options found, try --help parsing
        if not completions:
            _, help_flags = get_help_completions(command_name)
            for short_flag, long_flag, description in help_flags:
                self._add_flag_completion(
                    short_flag, long_flag, description, prefix, completions, seen_flags, boost=0.0
                )

        return sorted(completions, key=lambda x: (-x.score, x.text))

    def _add_flag_completion(
        self,
        short_flag: str | None,
        long_flag: str | None,
        description: str | None,
        prefix: str,
        completions: list[CompletionItem],
        seen_flags: set[str],
        boost: float = 0.0,
    ) -> None:
        """Add a flag completion with both short and long forms shown."""
        # Build display text showing both forms when available
        if short_flag and long_flag:
            display_text = f"{short_flag}, {long_flag}"
        elif long_flag:
            display_text = long_flag
        elif short_flag:
            display_text = short_flag
        else:
            return

        # Determine which form to insert (prefer long form for clarity)
        insert_text = long_flag if long_flag else short_flag

        # Check if this matches the prefix
        matches_prefix = (
            (long_flag and long_flag.startswith(prefix)) or
            (short_flag and short_flag.startswith(prefix))
        )

        if matches_prefix and insert_text not in seen_flags:
            score = self._calculate_score(insert_text, prefix)
            score = min(score + boost, 1.0)
            completions.append(
                CompletionItem(
                    text=display_text,
                    type="option",
                    description=description,
                    insert_text=insert_text,
                    score=score,
                )
            )
            seen_flags.add(insert_text)
            if short_flag:
                seen_flags.add(short_flag)
            if long_flag:
                seen_flags.add(long_flag)

    def _add_option_completions(
        self,
        option: CommandOption,
        prefix: str,
        completions: list[CompletionItem],
        seen_flags: set[str],
    ) -> None:
        """Add option to completions list if it matches prefix."""
        # Check long flag
        if option.long_flag and option.long_flag.startswith(prefix) and option.long_flag not in seen_flags:
            score = self._calculate_score(option.long_flag, prefix)
            completions.append(
                CompletionItem(
                    text=option.long_flag,
                    type="option",
                    description=option.description,
                    insert_text=option.long_flag,
                    score=score,
                )
            )
            seen_flags.add(option.long_flag)

        # Check short flag
        if option.short_flag and option.short_flag.startswith(prefix) and option.short_flag not in seen_flags:
            score = self._calculate_score(option.short_flag, prefix)
            completions.append(
                CompletionItem(
                    text=option.short_flag,
                    type="option",
                    description=option.description,
                    insert_text=option.short_flag,
                    score=score,
                )
            )
            seen_flags.add(option.short_flag)

    def _calculate_score(self, candidate: str, prefix: str) -> float:
        """
        Calculate match score for a candidate.

        Higher score = better match.
        """
        if not prefix:
            return 0.5  # Default score for empty prefix

        # Exact match
        if candidate == prefix:
            return 1.0

        # Prefix match (case-sensitive)
        if candidate.startswith(prefix):
            # Longer match = higher score
            return 0.9 * (len(prefix) / len(candidate))

        # Case-insensitive prefix match
        if candidate.lower().startswith(prefix.lower()):
            return 0.7 * (len(prefix) / len(candidate))

        # Contains match
        if prefix.lower() in candidate.lower():
            return 0.5 * (len(prefix) / len(candidate))

        return 0.0

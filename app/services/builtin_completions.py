"""Built-in completions for common CLI tools."""

import subprocess
import re
from functools import lru_cache


@lru_cache(maxsize=100)
def parse_help_output(command: str) -> tuple[list[tuple[str, str]], list[tuple[str | None, str | None, str | None]]]:
    """
    Parse --help output for a command to extract subcommands and flags.

    Returns:
        Tuple of (subcommands, flags) where:
        - subcommands: list of (name, description)
        - flags: list of (short_flag, long_flag, description)
    """
    subcommands: list[tuple[str, str]] = []
    flags: list[tuple[str | None, str | None, str | None]] = []

    try:
        # Try --help first, fall back to -h
        result = subprocess.run(
            [command, "--help"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        output = result.stdout or result.stderr

        if not output:
            result = subprocess.run(
                [command, "-h"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            output = result.stdout or result.stderr

        if not output:
            return ([], [])

        seen_flags = set()

        # Parse flags from usage line: [-v | --version] or [-h | --help]
        usage_flag_pattern = r'\[(-[a-zA-Z])\s*\|\s*(--[\w-]+)\]'
        for match in re.finditer(usage_flag_pattern, output):
            short, long = match.groups()
            if long not in seen_flags:
                flags.append((short, long, None))
                seen_flags.add(long)

        # Parse flags: match patterns like -f, --flag, -f/--flag DESCRIPTION
        flag_patterns = [
            # Pattern: -s, --long   description (common format)
            r'^\s+(-[a-zA-Z]),?\s+(--[\w-]+)(?:\s+\S+)?\s{2,}(.+?)$',
            # Pattern: --long   description
            r'^\s+()(--[\w-]+)(?:\s+\S+)?\s{2,}(.+?)$',
            # Pattern: -s   description
            r'^\s+(-[a-zA-Z])()(?:\s+\S+)?\s{2,}(.+?)$',
            # Pattern: -s, --long=VALUE   description
            r'^\s+(-[a-zA-Z]),?\s+(--[\w-]+)(?:=\S+)?\s{2,}(.+?)$',
        ]

        for line in output.split('\n'):
            # Try each flag pattern
            for pattern in flag_patterns:
                match = re.match(pattern, line)
                if match:
                    groups = match.groups()
                    short_flag = groups[0] if groups[0] else None
                    long_flag = groups[1] if groups[1] else None
                    description = groups[2].strip() if len(groups) > 2 else None

                    key = long_flag or short_flag
                    if key and key not in seen_flags:
                        flags.append((short_flag, long_flag, description))
                        seen_flags.add(key)
                    break

            # Parse subcommands: look for lines like "  command   description"
            # Usually in a "Commands:" or "Available commands:" section
            subcmd_match = re.match(r'^\s{2,4}([a-z][\w-]+)\s{2,}(.+?)$', line)
            if subcmd_match:
                name, desc = subcmd_match.groups()
                # Filter out likely non-commands (common words)
                if name not in ('the', 'and', 'for', 'with', 'from', 'this', 'that', 'usage', 'options'):
                    subcommands.append((name, desc.strip()))

        return (subcommands, flags)

    except (subprocess.TimeoutExpired, FileNotFoundError, PermissionError):
        return ([], [])


def get_help_completions(command: str) -> tuple[list[tuple[str, str]], list[tuple[str | None, str | None, str | None]]]:
    """Get completions from --help output for a command."""
    return parse_help_output(command)


# Common subcommands for popular CLI tools
# Format: {command: [(subcommand, description), ...]}
BUILTIN_SUBCOMMANDS: dict[str, list[tuple[str, str]]] = {
    "brew": [
        ("install", "Install a formula or cask"),
        ("uninstall", "Uninstall a formula or cask"),
        ("upgrade", "Upgrade outdated formulae and casks"),
        ("update", "Fetch the newest version of Homebrew"),
        ("list", "List all installed formulae and casks"),
        ("search", "Search for formulae and casks"),
        ("info", "Show information about a formula or cask"),
        ("outdated", "List installed formulae with newer versions"),
        ("cleanup", "Remove stale lock files and outdated packages"),
        ("doctor", "Check your system for potential problems"),
        ("services", "Manage background services"),
        ("tap", "Add a new tap repository"),
        ("untap", "Remove a tapped repository"),
        ("cask", "Install macOS applications"),
        ("pin", "Pin a formula to prevent upgrades"),
        ("unpin", "Unpin a formula to allow upgrades"),
        ("deps", "Show dependencies for a formula"),
        ("uses", "Show formulae that depend on a formula"),
        ("home", "Open a formula's homepage"),
        ("edit", "Edit a formula"),
    ],
    "git": [
        ("status", "Show the working tree status"),
        ("add", "Add file contents to the index"),
        ("commit", "Record changes to the repository"),
        ("push", "Update remote refs along with objects"),
        ("pull", "Fetch from and integrate with another repository"),
        ("clone", "Clone a repository into a new directory"),
        ("checkout", "Switch branches or restore files"),
        ("branch", "List, create, or delete branches"),
        ("merge", "Join two or more development histories"),
        ("rebase", "Reapply commits on top of another base"),
        ("fetch", "Download objects and refs from another repository"),
        ("log", "Show commit logs"),
        ("diff", "Show changes between commits"),
        ("stash", "Stash the changes in a dirty working directory"),
        ("reset", "Reset current HEAD to the specified state"),
        ("remote", "Manage set of tracked repositories"),
        ("tag", "Create, list, delete or verify a tag"),
        ("init", "Create an empty Git repository"),
        ("show", "Show various types of objects"),
        ("blame", "Show what revision and author last modified each line"),
        ("cherry-pick", "Apply the changes introduced by some commits"),
        ("revert", "Revert some existing commits"),
        ("restore", "Restore working tree files"),
        ("switch", "Switch branches"),
        ("worktree", "Manage multiple working trees"),
    ],
    "docker": [
        ("run", "Run a command in a new container"),
        ("ps", "List containers"),
        ("images", "List images"),
        ("build", "Build an image from a Dockerfile"),
        ("pull", "Pull an image from a registry"),
        ("push", "Push an image to a registry"),
        ("exec", "Run a command in a running container"),
        ("stop", "Stop running containers"),
        ("start", "Start stopped containers"),
        ("rm", "Remove containers"),
        ("rmi", "Remove images"),
        ("logs", "Fetch the logs of a container"),
        ("compose", "Docker Compose commands"),
        ("volume", "Manage volumes"),
        ("network", "Manage networks"),
        ("inspect", "Return low-level information on objects"),
        ("system", "Manage Docker"),
        ("container", "Manage containers"),
        ("image", "Manage images"),
        ("login", "Log in to a Docker registry"),
        ("logout", "Log out from a Docker registry"),
        ("tag", "Create a tag TARGET_IMAGE that refers to SOURCE_IMAGE"),
    ],
    "npm": [
        ("install", "Install a package"),
        ("uninstall", "Remove a package"),
        ("update", "Update packages"),
        ("run", "Run a script"),
        ("start", "Start a package"),
        ("test", "Test a package"),
        ("build", "Build a package"),
        ("init", "Create a package.json file"),
        ("publish", "Publish a package"),
        ("search", "Search for packages"),
        ("info", "Show package information"),
        ("list", "List installed packages"),
        ("outdated", "Check for outdated packages"),
        ("audit", "Run a security audit"),
        ("ci", "Clean install"),
        ("cache", "Manage the npm cache"),
        ("config", "Manage npm configuration"),
        ("link", "Create a symlink to a package"),
        ("pack", "Create a tarball from a package"),
        ("version", "Bump a package version"),
    ],
    "yarn": [
        ("add", "Add a package"),
        ("remove", "Remove a package"),
        ("install", "Install all dependencies"),
        ("upgrade", "Upgrade packages"),
        ("run", "Run a script"),
        ("start", "Start a package"),
        ("test", "Test a package"),
        ("build", "Build a package"),
        ("init", "Create a package.json file"),
        ("publish", "Publish a package"),
        ("info", "Show package information"),
        ("list", "List installed packages"),
        ("outdated", "Check for outdated packages"),
        ("audit", "Run a security audit"),
        ("cache", "Manage the yarn cache"),
        ("config", "Manage yarn configuration"),
        ("link", "Create a symlink to a package"),
        ("pack", "Create a tarball from a package"),
        ("version", "Bump a package version"),
        ("why", "Show why a package is installed"),
        ("workspace", "Run commands in workspaces"),
    ],
    "kubectl": [
        ("get", "Display resources"),
        ("describe", "Show details of a resource"),
        ("create", "Create a resource"),
        ("delete", "Delete resources"),
        ("apply", "Apply a configuration"),
        ("edit", "Edit a resource"),
        ("logs", "Print container logs"),
        ("exec", "Execute a command in a container"),
        ("port-forward", "Forward ports to a pod"),
        ("run", "Run a particular image"),
        ("expose", "Expose a resource as a service"),
        ("scale", "Set a new size for a deployment"),
        ("rollout", "Manage the rollout of a resource"),
        ("config", "Modify kubeconfig files"),
        ("cluster-info", "Display cluster info"),
        ("top", "Display resource usage"),
        ("attach", "Attach to a running container"),
        ("cp", "Copy files and directories"),
        ("auth", "Inspect authorization"),
        ("debug", "Create debugging sessions"),
    ],
    "cargo": [
        ("build", "Compile the current package"),
        ("run", "Run the current package"),
        ("test", "Run the tests"),
        ("check", "Check the current package"),
        ("clean", "Remove the target directory"),
        ("doc", "Build documentation"),
        ("new", "Create a new package"),
        ("init", "Initialize a new package"),
        ("add", "Add dependencies"),
        ("remove", "Remove dependencies"),
        ("update", "Update dependencies"),
        ("search", "Search for crates"),
        ("publish", "Publish a package"),
        ("install", "Install a Rust binary"),
        ("uninstall", "Uninstall a Rust binary"),
        ("fmt", "Format Rust code"),
        ("clippy", "Run clippy lints"),
        ("bench", "Run benchmarks"),
        ("tree", "Display dependency tree"),
        ("fix", "Automatically fix lint warnings"),
    ],
    "python": [
        ("-m", "Run library module as a script"),
        ("-c", "Execute code from command line"),
        ("-i", "Run interactively after script"),
        ("-V", "Print version"),
        ("--version", "Print version"),
        ("--help", "Print help"),
    ],
    "pip": [
        ("install", "Install packages"),
        ("uninstall", "Uninstall packages"),
        ("freeze", "Output installed packages"),
        ("list", "List installed packages"),
        ("show", "Show package information"),
        ("search", "Search PyPI for packages"),
        ("download", "Download packages"),
        ("wheel", "Build wheels from requirements"),
        ("check", "Verify installed packages"),
        ("config", "Manage configuration"),
        ("cache", "Manage pip cache"),
        ("index", "Inspect package index"),
    ],
    "uv": [
        ("pip", "Manage pip packages"),
        ("venv", "Create a virtual environment"),
        ("run", "Run a command in the environment"),
        ("sync", "Sync dependencies"),
        ("lock", "Lock dependencies"),
        ("add", "Add a dependency"),
        ("remove", "Remove a dependency"),
        ("tree", "Show dependency tree"),
        ("cache", "Manage the cache"),
        ("self", "Manage uv itself"),
        ("python", "Manage Python installations"),
        ("tool", "Manage tools"),
    ],
    "gh": [
        ("repo", "Manage repositories"),
        ("issue", "Manage issues"),
        ("pr", "Manage pull requests"),
        ("workflow", "View and run workflows"),
        ("run", "View and manage workflow runs"),
        ("release", "Manage releases"),
        ("gist", "Manage gists"),
        ("api", "Make an authenticated API request"),
        ("auth", "Authenticate with GitHub"),
        ("config", "Manage configuration"),
        ("alias", "Create command aliases"),
        ("browse", "Open repository in browser"),
        ("codespace", "Manage codespaces"),
        ("extension", "Manage extensions"),
        ("label", "Manage labels"),
        ("search", "Search for repositories, issues, or pull requests"),
        ("secret", "Manage secrets"),
        ("ssh-key", "Manage SSH keys"),
        ("status", "Print status information"),
        ("variable", "Manage variables"),
    ],
    "make": [
        ("all", "Build all targets"),
        ("clean", "Remove build artifacts"),
        ("install", "Install the built files"),
        ("test", "Run tests"),
        ("build", "Build the project"),
        ("help", "Show help"),
    ],
    "swift": [
        ("build", "Build Swift packages"),
        ("run", "Run an executable"),
        ("test", "Run package tests"),
        ("package", "Manage Swift packages"),
        ("repl", "Start Swift REPL"),
    ],
    "xcodebuild": [
        ("-list", "List targets and configurations"),
        ("-showsdks", "List available SDKs"),
        ("clean", "Clean build products"),
        ("build", "Build the target"),
        ("test", "Run tests"),
        ("archive", "Archive the target"),
        ("-exportArchive", "Export an archive"),
    ],
    "code": [
        (".", "Open current directory"),
        ("--diff", "Compare two files"),
        ("--goto", "Open file at line and column"),
        ("--new-window", "Force new window"),
        ("--reuse-window", "Force reuse window"),
        ("--wait", "Wait for window to close"),
        ("--install-extension", "Install an extension"),
        ("--uninstall-extension", "Uninstall an extension"),
        ("--list-extensions", "List installed extensions"),
    ],
    "claude": [
        ("chat", "Start an interactive chat"),
        ("--help", "Show help"),
        ("--version", "Show version"),
        ("-p", "Run with a prompt"),
        ("--continue", "Continue last conversation"),
        ("--resume", "Resume a specific conversation"),
    ],
}

# Common flags for popular commands
BUILTIN_FLAGS: dict[str, list[tuple[str, str, str | None]]] = {
    # command: [(short_flag, long_flag, description), ...]
    "brew": [
        ("-v", "--verbose", "Show more output"),
        ("-d", "--debug", "Show debug output"),
        ("-f", "--force", "Force operation"),
        ("-q", "--quiet", "Make output quieter"),
        (None, "--cask", "Treat as cask"),
        (None, "--formula", "Treat as formula"),
    ],
    "git": [
        ("-v", "--verbose", "Be verbose"),
        ("-q", "--quiet", "Be quiet"),
        ("-f", "--force", "Force operation"),
        ("-n", "--dry-run", "Dry run"),
        ("-m", "--message", "Commit message"),
        ("-a", "--all", "Stage all changes"),
        ("-b", "--branch", "Branch name"),
        ("-p", "--patch", "Interactive patch"),
        (None, "--amend", "Amend previous commit"),
        (None, "--no-edit", "Use previous commit message"),
    ],
    "docker": [
        ("-d", "--detach", "Run in background"),
        ("-i", "--interactive", "Keep STDIN open"),
        ("-t", "--tty", "Allocate a pseudo-TTY"),
        ("-p", "--publish", "Publish port"),
        ("-v", "--volume", "Bind mount a volume"),
        ("-e", "--env", "Set environment variable"),
        (None, "--rm", "Remove container after exit"),
        (None, "--name", "Assign a name to container"),
    ],
}


def get_builtin_subcommands(command: str) -> list[tuple[str, str]]:
    """Get built-in subcommands for a command."""
    return BUILTIN_SUBCOMMANDS.get(command, [])


def get_builtin_flags(command: str) -> list[tuple[str, str, str | None]]:
    """Get built-in flags for a command."""
    return BUILTIN_FLAGS.get(command, [])

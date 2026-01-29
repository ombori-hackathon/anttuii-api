"""Tests for completion API endpoints and engine."""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db import Base, get_db
from app.main import app
from app.models.command import Command, CommandOption, Subcommand
from app.services.command_indexer import CommandIndexer
from app.services.completion_engine import CompletionEngine

# Test database URL (SQLite in-memory for speed)
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="function")
def test_engine():
    """Create a test database engine."""
    engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def test_db(test_engine):
    """Create a test database session."""
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def override_get_db(test_db):
    """Override the get_db dependency."""

    def _override_get_db():
        try:
            yield test_db
        finally:
            pass

    return _override_get_db


@pytest_asyncio.fixture(scope="function")
async def async_client(override_get_db):
    """Create an async test client."""
    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def sample_commands(test_db: Session):
    """Seed database with sample commands for testing."""
    # Create git command with subcommands and options
    git_cmd = Command(name="git", path="/usr/bin/git", description="Version control system")
    test_db.add(git_cmd)
    test_db.flush()

    # Add git subcommands
    git_commit = Subcommand(
        command_id=git_cmd.id, name="commit", description="Record changes to repository"
    )
    git_push = Subcommand(
        command_id=git_cmd.id, name="push", description="Update remote refs"
    )
    git_pull = Subcommand(
        command_id=git_cmd.id, name="pull", description="Fetch and merge from remote"
    )
    test_db.add_all([git_commit, git_push, git_pull])
    test_db.flush()

    # Add git command-level options
    git_version_opt = CommandOption(
        command_id=git_cmd.id,
        long_flag="--version",
        short_flag="-v",
        description="Display version",
        takes_value=False,
    )
    git_help_opt = CommandOption(
        command_id=git_cmd.id,
        long_flag="--help",
        short_flag="-h",
        description="Display help",
        takes_value=False,
    )
    test_db.add_all([git_version_opt, git_help_opt])

    # Add git commit subcommand options
    commit_message_opt = CommandOption(
        command_id=git_cmd.id,
        subcommand_id=git_commit.id,
        long_flag="--message",
        short_flag="-m",
        description="Commit message",
        takes_value=True,
    )
    commit_amend_opt = CommandOption(
        command_id=git_cmd.id,
        subcommand_id=git_commit.id,
        long_flag="--amend",
        description="Amend previous commit",
        takes_value=False,
    )
    test_db.add_all([commit_message_opt, commit_amend_opt])

    # Create more commands for prefix testing
    grep_cmd = Command(name="grep", path="/usr/bin/grep", description="Search text patterns")
    ls_cmd = Command(name="ls", path="/bin/ls", description="List directory contents")
    gzip_cmd = Command(name="gzip", path="/usr/bin/gzip", description="Compress files")

    test_db.add_all([grep_cmd, ls_cmd, gzip_cmd])
    test_db.commit()

    return {
        "git": git_cmd,
        "grep": grep_cmd,
        "ls": ls_cmd,
        "gzip": gzip_cmd,
    }


# ==================== ENDPOINT TESTS ====================


@pytest.mark.asyncio
async def test_completions_endpoint_returns_valid_response(
    async_client: AsyncClient, sample_commands
):
    """Test POST /api/v1/completions returns valid CompletionResponse."""
    response = await async_client.post(
        "/api/v1/completions",
        json={
            "input": "gi",
            "cursor_position": 2,
            "cwd": "/tmp",
            "shell": "zsh",
        },
    )

    assert response.status_code == 200
    data = response.json()

    # Check response structure
    assert "completions" in data
    assert "prefix_length" in data
    assert isinstance(data["completions"], list)
    assert data["prefix_length"] == 2  # Length of "gi"

    # Check completions contain expected commands
    completion_texts = [c["text"] for c in data["completions"]]
    assert "git" in completion_texts or "gzip" in completion_texts


@pytest.mark.asyncio
async def test_completions_endpoint_empty_input(
    async_client: AsyncClient, sample_commands
):
    """Test with empty input returns empty completions."""
    response = await async_client.post(
        "/api/v1/completions",
        json={
            "input": "",
            "cursor_position": 0,
            "cwd": "/tmp",
            "shell": "zsh",
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["completions"] == []
    assert data["prefix_length"] == 0


@pytest.mark.asyncio
async def test_completions_endpoint_partial_command(
    async_client: AsyncClient, sample_commands
):
    """Test with partial command like 'gi' returns git if indexed."""
    response = await async_client.post(
        "/api/v1/completions",
        json={
            "input": "gi",
            "cursor_position": 2,
            "cwd": "/tmp",
            "shell": "zsh",
        },
    )

    assert response.status_code == 200
    data = response.json()

    # Should return git (and possibly gzip)
    completion_texts = [c["text"] for c in data["completions"]]
    assert "git" in completion_texts
    # gzip might also be returned if it starts with "gi"
    assert len(completion_texts) >= 1
    assert data["prefix_length"] == 2


@pytest.mark.asyncio
async def test_completions_endpoint_subcommand_completion(
    async_client: AsyncClient, sample_commands
):
    """Test completing git subcommands."""
    response = await async_client.post(
        "/api/v1/completions",
        json={
            "input": "git pu",
            "cursor_position": 6,
            "cwd": "/tmp",
            "shell": "zsh",
        },
    )

    assert response.status_code == 200
    data = response.json()

    # Should return push and pull
    completion_texts = [c["text"] for c in data["completions"]]
    assert "push" in completion_texts
    assert "pull" in completion_texts
    assert data["prefix_length"] == 2  # Length of "pu"


@pytest.mark.asyncio
async def test_completions_endpoint_option_completion(
    async_client: AsyncClient, sample_commands
):
    """Test completing command options."""
    response = await async_client.post(
        "/api/v1/completions",
        json={
            "input": "git commit --",
            "cursor_position": 13,
            "cwd": "/tmp",
            "shell": "zsh",
        },
    )

    assert response.status_code == 200
    data = response.json()

    # Should return options like --message, --amend
    completion_texts = [c["text"] for c in data["completions"]]
    assert "--message" in completion_texts or "--amend" in completion_texts
    assert data["prefix_length"] == 2  # Length of "--"


# ==================== COMMANDS ENDPOINT TESTS ====================


@pytest.mark.asyncio
async def test_commands_endpoint_returns_list(
    async_client: AsyncClient, sample_commands
):
    """Test GET /api/v1/commands returns list of commands."""
    response = await async_client.get("/api/v1/commands")

    assert response.status_code == 200
    data = response.json()

    assert isinstance(data, list)
    assert len(data) > 0

    # Check response contains expected fields
    first_command = data[0]
    assert "id" in first_command
    assert "name" in first_command
    assert "path" in first_command


@pytest.mark.asyncio
async def test_commands_endpoint_contains_expected_fields(
    async_client: AsyncClient, sample_commands
):
    """Test response contains expected fields (id, name, path)."""
    response = await async_client.get("/api/v1/commands")

    assert response.status_code == 200
    data = response.json()

    # Find git command
    git_commands = [c for c in data if c["name"] == "git"]
    assert len(git_commands) == 1

    git_cmd = git_commands[0]
    assert git_cmd["id"] > 0
    assert git_cmd["name"] == "git"
    assert git_cmd["path"] == "/usr/bin/git"
    assert git_cmd["description"] == "Version control system"


@pytest.mark.asyncio
async def test_commands_endpoint_sorted_by_name(
    async_client: AsyncClient, sample_commands
):
    """Test commands are sorted alphabetically by name."""
    response = await async_client.get("/api/v1/commands")

    assert response.status_code == 200
    data = response.json()

    names = [c["name"] for c in data]
    assert names == sorted(names)


# ==================== COMPLETION ENGINE TESTS ====================


def test_completion_engine_get_completions_command_prefix(
    test_db: Session, sample_commands
):
    """Test CompletionEngine.get_completions with command prefix."""
    # Note: The router calls this as a static method, but the implementation is an instance method
    # We need to test it as it's defined in the class
    engine = CompletionEngine()

    completions = engine.get_completions(
        db=test_db,
        input="gi",
        cursor_position=2,
    )

    # Should return git and gzip
    completion_texts = [c.text for c in completions]
    assert len(completion_texts) >= 1  # At least one match
    assert any(name.startswith("gi") for name in completion_texts)

    # Check completions are properly typed
    for c in completions:
        assert c.type == "command"
        assert c.insert_text == c.text
        assert c.score > 0


def test_completion_engine_exact_match_command(test_db: Session, sample_commands):
    """Test exact match has highest score."""
    engine = CompletionEngine()

    completions = engine.get_completions(
        db=test_db,
        input="git",
        cursor_position=3,
    )

    # git should be first with highest score
    assert len(completions) > 0
    git_completion = next((c for c in completions if c.text == "git"), None)
    assert git_completion is not None
    assert git_completion.score > 0.8  # High score for exact prefix match


def test_completion_engine_subcommand_completion(test_db: Session, sample_commands):
    """Test subcommand completion."""
    engine = CompletionEngine()

    # Need to refresh the session to avoid stale data
    test_db.expire_all()

    completions = engine.get_completions(
        db=test_db,
        input="git co",
        cursor_position=6,
    )

    # Should return commit
    completion_texts = [c.text for c in completions]
    assert "commit" in completion_texts

    # Check type is subcommand
    commit_completion = next((c for c in completions if c.text == "commit"), None)
    assert commit_completion is not None
    assert commit_completion.type == "subcommand"


def test_completion_engine_option_completion(test_db: Session, sample_commands):
    """Test option/flag completion."""
    engine = CompletionEngine()

    # Need to refresh the session to avoid stale data
    test_db.expire_all()

    completions = engine.get_completions(
        db=test_db,
        input="git commit -m",
        cursor_position=13,
    )

    # Should return options containing -m or --message (may be combined like "-m, --message")
    completion_texts = [c.text for c in completions]
    assert any("-m" in text or "--message" in text for text in completion_texts)

    # Check type is option
    for c in completions:
        assert c.type == "option"


def test_completion_engine_empty_input(test_db: Session, sample_commands):
    """Test empty input returns empty list."""
    engine = CompletionEngine()

    completions = engine.get_completions(
        db=test_db,
        input="",
        cursor_position=0,
    )

    assert completions == []


def test_completion_engine_no_matches(test_db: Session, sample_commands):
    """Test input with no matches returns empty list."""
    engine = CompletionEngine()

    completions = engine.get_completions(
        db=test_db,
        input="zzzzz",
        cursor_position=5,
    )

    assert completions == []


def test_completion_engine_scoring_order(test_db: Session, sample_commands):
    """Test scoring order: exact match > prefix > contains."""
    engine = CompletionEngine()

    # Test prefix matching - both should match but git should score higher
    completions = engine.get_completions(
        db=test_db,
        input="g",
        cursor_position=1,
    )

    # All g* commands should be returned and sorted by score
    assert len(completions) > 0
    # First should be one of the g* commands
    assert completions[0].text.startswith("g")


# ==================== COMMAND INDEXER TESTS ====================


def test_command_indexer_scan_path_directories():
    """Test scan_path_directories returns executables."""
    indexer = CommandIndexer()
    commands = indexer.scan_path_directories()

    # Should find some commands
    assert len(commands) > 0

    # Check structure: list of (name, path) tuples
    for cmd_name, cmd_path in commands:
        assert isinstance(cmd_name, str)
        assert isinstance(cmd_path, str)
        assert len(cmd_name) > 0
        assert len(cmd_path) > 0

    # Should find common commands like ls, cat, etc.
    command_names = [name for name, _ in commands]
    assert "ls" in command_names or "cat" in command_names or "git" in command_names


def test_command_indexer_scans_usr_bin():
    """Test paths like /usr/bin are scanned."""
    indexer = CommandIndexer()
    commands = indexer.scan_path_directories()

    # Check that some commands come from /usr/bin or /bin
    paths = [path for _, path in commands]
    usr_bin_commands = [p for p in paths if "/usr/bin" in p or "/bin" in p]

    assert len(usr_bin_commands) > 0


def test_command_indexer_index_commands(test_db: Session):
    """Test index_commands creates database entries."""
    indexer = CommandIndexer()

    # Index commands
    result = indexer.index_commands(test_db)

    assert "created" in result
    assert "updated" in result
    assert result["created"] > 0

    # Verify commands were created in database
    commands = test_db.query(Command).all()
    assert len(commands) > 0


def test_command_indexer_no_duplicates(test_db: Session):
    """Test indexer doesn't create duplicates."""
    indexer = CommandIndexer()

    # Index twice
    result1 = indexer.index_commands(test_db)
    result2 = indexer.index_commands(test_db)

    # Second run should not create new commands
    assert result1["created"] > 0
    assert result2["created"] == 0

    # Verify no duplicate command names
    commands = test_db.query(Command).all()
    command_names = [c.name for c in commands]
    assert len(command_names) == len(set(command_names))


def test_command_indexer_updates_changed_paths(test_db: Session):
    """Test indexer updates path if it changes."""
    # Create a command manually
    test_cmd = Command(name="test_cmd", path="/old/path")
    test_db.add(test_cmd)
    test_db.commit()

    # Mock scan_path_directories to return updated path
    indexer = CommandIndexer()
    original_scan = indexer.scan_path_directories

    def mock_scan():
        return [("test_cmd", "/new/path")]

    indexer.scan_path_directories = mock_scan

    # Run indexer
    result = indexer.index_commands(test_db)

    # Should have updated the path
    assert result["updated"] == 1
    assert result["created"] == 0

    # Verify path was updated
    updated_cmd = test_db.query(Command).filter(Command.name == "test_cmd").first()
    assert updated_cmd.path == "/new/path"

    # Restore original method
    indexer.scan_path_directories = original_scan


# ==================== SCORE CALCULATION TESTS ====================


def test_completion_engine_calculate_score_exact_match():
    """Test exact match returns 1.0."""
    engine = CompletionEngine()
    score = engine._calculate_score("git", "git")
    assert score == 1.0


def test_completion_engine_calculate_score_prefix_match():
    """Test prefix match returns high score."""
    engine = CompletionEngine()
    score = engine._calculate_score("git", "gi")
    assert 0.5 < score < 1.0


def test_completion_engine_calculate_score_contains():
    """Test contains match returns lower score."""
    engine = CompletionEngine()
    score = engine._calculate_score("gitignore", "ignore")
    assert 0 < score < 0.5


def test_completion_engine_calculate_score_no_match():
    """Test no match returns 0.0."""
    engine = CompletionEngine()
    score = engine._calculate_score("git", "xyz")
    assert score == 0.0


def test_completion_engine_calculate_score_empty_prefix():
    """Test empty prefix returns default score."""
    engine = CompletionEngine()
    score = engine._calculate_score("git", "")
    assert score == 0.5

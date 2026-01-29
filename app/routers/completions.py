from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.command import Command
from app.schemas.completion import (
    CommandInfo,
    CompletionRequest,
    CompletionResponse,
)
from app.services.completion_engine import CompletionEngine
from app.services.man_parser import ManParser

router = APIRouter(prefix="/api/v1")


@router.post("/completions", response_model=CompletionResponse)
async def get_completions(
    request: CompletionRequest,
    db: Session = Depends(get_db),
):
    """
    Get command completions based on user input.

    Takes the current command line input and cursor position,
    returns relevant completions with type and description.
    """
    # Get completions from the completion engine
    engine = CompletionEngine()
    completions = engine.get_completions(
        db=db,
        input=request.input,
        cursor_position=request.cursor_position,
    )

    # Calculate prefix length (how many characters of current word to replace)
    # Extract the current word being typed
    text_before_cursor = request.input[:request.cursor_position]
    words = text_before_cursor.split()

    if not words or text_before_cursor.endswith(" "):
        prefix_length = 0
    else:
        # Get the last word being typed
        current_word = words[-1]
        prefix_length = len(current_word)

    return CompletionResponse(
        completions=completions,
        prefix_length=prefix_length,
    )


@router.get("/commands", response_model=list[CommandInfo])
async def get_commands(db: Session = Depends(get_db)):
    """
    Get all indexed commands from the database.

    Returns a list of all available commands with their metadata.
    """
    commands = db.query(Command).order_by(Command.name).all()
    return commands


@router.get("/commands/{name}/help")
async def get_command_help(name: str, db: Session = Depends(get_db)):
    """
    Get detailed help information for a specific command.

    Parses the man page for the command and returns structured information
    including description, subcommands, and options.
    """
    # Check if command exists in database
    command = db.query(Command).filter(Command.name == name).first()

    if not command:
        raise HTTPException(status_code=404, detail=f"Command '{name}' not found")

    # Parse the man page
    try:
        help_info = ManParser.parse_man_page(name)

        if not help_info:
            raise HTTPException(
                status_code=404,
                detail=f"No man page available for command '{name}'",
            )

        return {
            "description": help_info.get("description"),
            "subcommands": help_info.get("subcommands", []),
            "options": help_info.get("options", []),
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error parsing man page for '{name}': {str(e)}",
        )

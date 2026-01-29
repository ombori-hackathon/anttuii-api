from pydantic import BaseModel


class CompletionRequest(BaseModel):
    input: str
    cursor_position: int
    cwd: str
    shell: str = "zsh"


class CompletionItem(BaseModel):
    text: str
    type: str
    description: str | None = None
    insert_text: str
    score: float = 1.0


class CompletionResponse(BaseModel):
    completions: list[CompletionItem]
    prefix_length: int


class CommandInfo(BaseModel):
    id: int
    name: str
    path: str
    description: str | None = None

    class Config:
        from_attributes = True

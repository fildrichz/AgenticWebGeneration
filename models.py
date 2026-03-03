from typing import Optional
from pydantic import BaseModel, Field


class LeaderOutput(BaseModel):
    parts: list[str]        # ordered list of sub-tasks to implement
    architecture: str       # shared technical decisions for all parts to follow


class CheckerOutput(BaseModel):
    satisfied: bool
    feedback: str
    give_up: bool = False   # requirement is non-implementable via code generation


class BossOutput(BaseModel):
    satisfied: bool
    feedback: str
    part_to_fix: Optional[int] = None   # 0-based index into parts
    give_up: bool = False               # no further progress is possible on this part


class IntakeOutput(BaseModel):
    message: str        # what the boss says to the client
    ready: bool         # true when requirements are clear enough to start
    requirements: str   # running summary of what to build (updated each turn)


class CoderOutput(BaseModel):
    summary: str              # what was written and why
    blockers: list[str] = []  # things that can't be implemented — require brief revision


class ClientReviewOutput(BaseModel):
    approved: bool
    fix_instructions: str       # what needs to change (empty if approved)
    part_to_fix: Optional[int] = None   # which part index to fix


class SharedDatabase(BaseModel):
    task: str = ""
    parts: list[str] = Field(default_factory=list)
    architecture: str = ""
    current_part_index: int = 0
    coder_brief: str = ""
    current_code: str = ""
    completed_code: dict[int, str] = Field(default_factory=dict)
    project_files: list[str] = Field(default_factory=list)
    checker_satisfied: bool = False
    checker_feedback: str = ""
    boss_satisfied: bool = False
    boss_feedback: str = ""
    boss_review_mode: bool = False
    part_feedback_history: dict[int, list[str]] = Field(default_factory=dict)
    checker_feedback_history: dict[int, list[str]] = Field(default_factory=dict)
    coder_blockers: list[str] = Field(default_factory=list)

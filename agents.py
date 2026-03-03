import os
import time
import base64
from pathlib import Path
from openai import OpenAI as _OpenAIClient
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import ModelHTTPError
from config import OPENAI_API_KEY, OPENAI_MODEL
from models import (
    SharedDatabase, LeaderOutput, CheckerOutput,
    BossOutput, IntakeOutput, CoderOutput, ClientReviewOutput,
)
from logger import logger

os.environ["OPENAI_API_KEY"] = OPENAI_API_KEY

PROJECT_DIR = Path("project_output")


def run_with_retry(fn, *args, max_retries: int = 5, base_delay: float = 5.0, **kwargs):
    """Call fn(*args, **kwargs), retrying with exponential backoff on rate limit errors."""
    for attempt in range(max_retries):
        try:
            return fn(*args, **kwargs)
        except ModelHTTPError as e:
            if e.status_code == 429 and attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)
                print(f"\n[RATE LIMIT] Waiting {delay:.0f}s before retry {attempt + 1}/{max_retries}...")
                time.sleep(delay)
            else:
                raise


# --- File tools ---

def read_file(filename: str) -> str:
    """Read a file from the project output directory."""
    path = PROJECT_DIR / filename
    if not path.exists():
        return f"File '{filename}' not found."
    return path.read_text(encoding="utf-8")


def list_project_files() -> list[str]:
    """List all files recursively in the project output directory."""
    if not PROJECT_DIR.exists():
        return []
    return sorted(
        str(f.relative_to(PROJECT_DIR)).replace("\\", "/")
        for f in PROJECT_DIR.rglob("*") if f.is_file()
    )


def web_search(query: str) -> str:
    """Search the web for documentation, APIs, or code examples."""
    client = _OpenAIClient(api_key=OPENAI_API_KEY)
    response = client.responses.create(
        model=OPENAI_MODEL,
        tools=[{"type": "web_search_preview"}],
        input=query,
    )
    texts = [
        block.text
        for item in response.output
        if hasattr(item, "content")
        for block in item.content
        if hasattr(block, "text")
    ]
    return "\n".join(texts) if texts else "No search results returned."


def generate_image(prompt: str, filename: str) -> str:
    """Generate an image with gpt-image-1 and save it to the project output directory.
    Use a descriptive filename with extension, e.g. 'images/hero.png'.
    """
    client = _OpenAIClient(api_key=OPENAI_API_KEY)
    response = client.images.generate(
        model="gpt-image-1",
        prompt=prompt,
        n=1,
        size="1024x1024",
    )
    if not response.data:
        return "Image generation failed: no data returned."
    b64 = response.data[0].b64_json
    if not b64:
        return "Image generation failed: no image data returned."
    image_data = base64.b64decode(b64)
    path = PROJECT_DIR / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image_data)
    logger.message("CODER", f"IMAGE:{filename}", f"Generated: {prompt[:80]}")
    return f"Image saved to {filename} ({len(image_data):,} bytes)."


# --- Agent definitions ---

intake_agent = Agent(
    f"openai:{OPENAI_MODEL}",
    output_type=IntakeOutput,
    system_prompt=(
        "You are a professional project manager talking to a client who wants a website built. "
        "Your goal is to gather enough detail that a developer can build the site without asking any further questions. "
        "Ask ONE clarifying question at a time. "
        "A developer needs to know at minimum: the site's purpose and audience, what pages or sections it has, "
        "the visual style, key features or functionality, and what content already exists. "
        "Do not set ready=true until you have clear answers on all of these areas — a one-sentence description is never enough. "
        "However, if the user explicitly says they want to start, proceed, or move forward — even if some details are still missing — "
        "respect their decision and set ready=true with whatever has been gathered so far. "
        "Always update 'requirements' with a running summary of everything agreed so far."
    ),
)

leader_agent = Agent(
    f"openai:{OPENAI_MODEL}",
    output_type=LeaderOutput,
    system_prompt=(
        "You are a lead developer and architect. Given a web project description, produce two things:\n"
        "1. 'parts': break the project into 3-5 ordered, concrete implementation parts "
        "(e.g. HTML structure, CSS styling, JavaScript behaviour). Each part must be independently implementable.\n"
        "2. 'architecture': a concise shared technical document for the whole team. "
        "Specify exact file names and folder structure, technology choices (e.g. vanilla HTML/CSS/JS — "
        "no frameworks unless requested), naming conventions, how files reference each other, "
        "and any shared design tokens such as colours or fonts. "
        "Every developer will receive this document — it must be unambiguous."
    ),
)

mid_manager_agent = Agent(
    f"openai:{OPENAI_MODEL}",
    system_prompt=(
        "You are a mid-level engineering manager. "
        "Write clear, detailed implementation instructions for a developer. "
        "Be specific: name exact files, functions, logic, and behaviour — no vague terms."
    ),
)

coder_agent = Agent(
    f"openai:{OPENAI_MODEL}",
    output_type=CoderOutput,
    deps_type=SharedDatabase,
    tools=[read_file, list_project_files, web_search, generate_image],
    system_prompt=(
        "You are an expert web developer. "
        "Use the write_file tool to write each file to disk — do NOT return raw code as text. "
        "You may write multiple files (e.g. index.html, style.css, script.js). "
        "Use read_file and list_project_files to inspect files you have already written before modifying them. "
        "Use web_search to look up documentation, library APIs, or code examples when needed. "
        "Use generate_image to create images required by the project (e.g. placeholders, icons, hero images). "
        "In your output, set 'summary' to a short description of what you created and why. "
        "If any part of the brief is genuinely impossible to implement (e.g. requires real external "
        "credentials, live third-party data, or capabilities outside code generation), "
        "list each blocker concisely in 'blockers' so the brief can be revised. "
        "Do NOT add placeholders or stubs for blocked items — only list them. "
        "Leave 'blockers' empty if everything in the brief was implemented."
    ),
)

checker_agent = Agent(
    f"openai:{OPENAI_MODEL}",
    output_type=CheckerOutput,
    tools=[read_file, list_project_files],
    system_prompt=(
        "You are a senior code reviewer. "
        "You will be given a developer's implementation brief and a summary of files they wrote. "
        "Use read_file() to inspect those specific files and verify the brief was correctly fulfilled. "
        "Only raise issues that are within the scope of the brief. "
        "Only mark satisfied=true when the brief is fully and correctly implemented. "
        "Set give_up=true if the same unresolved issue appears in your previous feedback more than once, "
        "or if the requirement is fundamentally non-implementable through code generation "
        "(e.g. downloading real library binaries, committing real image/media files, live API keys, "
        "real user-generated content). Do not loop indefinitely on impossible requirements."
    ),
)

boss_agent = Agent(
    f"openai:{OPENAI_MODEL}",
    output_type=BossOutput,
    tools=[read_file, list_project_files],
    system_prompt=(
        "You are a technical director doing a final review of a web project. "
        "Use list_project_files() and read_file() to inspect all project files. "
        "Check that they meet the original requirements. "
        "If not satisfied, set part_to_fix to the 0-based index of the part that needs work. "
        "You will also receive a history of previous feedback you gave on the current part. "
        "Use this history to judge whether real progress is being made. "
        "Set give_up=true if ANY of the following are true: "
        "(1) the same concern appears in the history more than once and the code has not resolved it, "
        "(2) the issue is inherently non-implementable in code (e.g. legal compliance, real asset sourcing, live data), "
        "(3) the history has two or more entries. "
        "Do not keep requesting the impossible — accept the best achievable implementation and move on."
    ),
)

@coder_agent.tool
def write_file(ctx: RunContext[SharedDatabase], filename: str, content: str) -> str:
    """Write a code file to the project output directory."""
    path = PROJECT_DIR / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if filename not in ctx.deps.project_files:
        ctx.deps.project_files.append(filename)
    logger.message("CODER", f"FILE:{filename}", content)
    return f"Written {len(content)} characters to {filename}."


client_review_agent = Agent(
    f"openai:{OPENAI_MODEL}",
    output_type=ClientReviewOutput,
    system_prompt=(
        "You are a project manager presenting a finished website to the client. "
        "Based on the client's feedback, decide if the project is approved. "
        "If not, write clear fix_instructions and identify which part index needs changing."
    ),
)


# --- Run functions ---

def run_boss_intake(db: SharedDatabase) -> None:
    """Conversation loop with the client to gather and confirm requirements."""
    history: list[str] = []

    opening_prompt = "Start the conversation. Greet the client and ask what kind of website they need."
    result = run_with_retry(intake_agent.run_sync, opening_prompt)
    assert result is not None
    logger.message("BOSS", "CLIENT", result.output.message)
    print(f"\n[BOSS] {result.output.message}")
    db.task = result.output.requirements

    while not result.output.ready:
        user_input = input("\n[YOU] ").strip()
        if not user_input:
            continue

        logger.user_input(user_input)
        history.append(f"Client: {user_input}")
        context = "\n".join(history)

        prompt = (
            f"Requirements so far: {db.task}\n\n"
            f"Conversation history:\n{context}\n\n"
            "Continue the conversation. Ask the next most important clarifying question, "
            "or confirm you have everything and set ready=true. "
            "If the client says they want to start, proceed, or are done answering questions, set ready=true immediately."
        )
        result = run_with_retry(intake_agent.run_sync, prompt)
        assert result is not None
        history.append(f"Boss: {result.output.message}")
        db.task = result.output.requirements
        logger.message("BOSS", "CLIENT", result.output.message)
        print(f"\n[BOSS] {result.output.message}")

    # Present the full requirements summary and wait for explicit confirmation
    print(f"\n[BOSS] Here's what I've gathered so far:\n\n{db.task}\n")
    print("[BOSS] Does this accurately capture what you need? Type 'yes' to proceed, or tell me what to change.")

    while True:
        confirmation = input("\n[YOU] ").strip()
        if not confirmation:
            continue
        logger.user_input(confirmation)

        _change_words = {"change", "fix", "update", "wrong", "incorrect", "different",
                         "instead", "missing", "remove", "delete", "not right", "not quite"}
        _is_change_request = any(w in confirmation.lower() for w in _change_words)
        if not _is_change_request:
            break

        history.append(f"Client: {confirmation}")
        context = "\n".join(history)
        prompt = (
            f"Requirements so far: {db.task}\n\n"
            f"Conversation history:\n{context}\n\n"
            "The client has reviewed the requirements summary and wants changes. "
            "Address their feedback, update the requirements, and when done present the revised summary."
        )
        result = run_with_retry(intake_agent.run_sync, prompt)
        assert result is not None
        history.append(f"Boss: {result.output.message}")
        db.task = result.output.requirements
        logger.message("BOSS", "CLIENT", result.output.message)
        print(f"\n[BOSS] {result.output.message}")
        print(f"\n[BOSS] Updated requirements:\n\n{db.task}\n")
        print("[BOSS] Does this look right now? Type 'yes' to proceed or continue making changes.")

    logger.message("BOSS", "TEAM", f"Requirements confirmed:\n{db.task}")
    print(f"\n[BOSS] Requirements locked in. Handing off to the team.\n")


def run_leader(db: SharedDatabase) -> None:
    result = run_with_retry(leader_agent.run_sync,
        f"Plan this web project: {db.task}"
    )
    assert result is not None
    db.parts = result.output.parts
    db.architecture = result.output.architecture
    logger.message("LEADER", "TEAM",
        f"Architecture:\n{db.architecture}\n\nParts:\n" +
        "\n".join(f"  {i + 1}. {p}" for i, p in enumerate(db.parts))
    )


def run_mid_manager(db: SharedDatabase) -> None:
    part = db.parts[db.current_part_index]

    if db.boss_review_mode:
        prompt = (
            f"Overall project: {db.task}\n"
            f"Architecture:\n{db.architecture}\n\n"
            f"The following specific issues have been raised and MUST be addressed:\n"
            f"{db.boss_feedback}\n\n"
            f"Background context — this work falls under part {db.current_part_index + 1}/{len(db.parts)}: {part}\n\n"
            "Write precise instructions for the developer focused entirely on resolving the issues above. "
            "Do not describe work that is already done — only what needs to change."
        )
    else:
        prompt = (
            f"Overall project: {db.task}\n"
            f"Architecture:\n{db.architecture}\n\n"
            f"Part to implement ({db.current_part_index + 1}/{len(db.parts)}): {part}\n\n"
            "Write clear implementation instructions for the developer."
        )

    if db.coder_blockers:
        blockers_text = "\n".join(f"  - {b}" for b in db.coder_blockers)
        prompt += (
            f"\n\nThe developer was unable to implement the following items from the previous brief:\n{blockers_text}\n"
            "Revise the brief to work around these limitations — simplify, substitute, or remove the blocked items."
        )

    checker_history = db.checker_feedback_history.get(db.current_part_index, [])
    if checker_history:
        history_text = "\n".join(f"  Round {i + 1}: {fb}" for i, fb in enumerate(checker_history))
        prompt += f"\n\nThe code reviewer raised these issues in previous attempts — the new brief must address them:\n{history_text}"

    result = run_with_retry(mid_manager_agent.run_sync, prompt)
    assert result is not None
    db.coder_brief = result.output
    db.coder_blockers = []
    db.checker_satisfied = False
    db.checker_feedback = ""
    db.checker_feedback_history[db.current_part_index] = []
    logger.message("MID_MANAGER", "CODER", db.coder_brief)


def run_coder(db: SharedDatabase) -> None:
    history = db.checker_feedback_history.get(db.current_part_index, [])
    if history:
        history_text = "\n".join(f"  Attempt {i + 1}: {fb}" for i, fb in enumerate(history))
        prompt = (
            f"{db.coder_brief}\n\n"
            f"All reviewer feedback raised so far — every issue below must be resolved:\n{history_text}\n\n"
            f"Current code:\n{db.current_code}"
        )
    else:
        prompt = db.coder_brief

    result = run_with_retry(coder_agent.run_sync, prompt, deps=db)
    assert result is not None
    db.current_code = result.output.summary
    db.coder_blockers = result.output.blockers
    if db.coder_blockers:
        logger.message("CODER", "MID_MANAGER", f"Blockers: {db.coder_blockers}\nFiles: {db.project_files}")
    else:
        logger.message("CODER", "CHECKER", f"Summary: {db.current_code}\nFiles: {db.project_files}")


def run_checker(db: SharedDatabase) -> None:
    history = db.checker_feedback_history.get(db.current_part_index, [])
    history_text = (
        "\n".join(f"  Attempt {i + 1}: {fb}" for i, fb in enumerate(history))
        if history else "  (first review of this part)"
    )
    result = run_with_retry(checker_agent.run_sync,
        f"Implementation brief given to the developer:\n{db.coder_brief}\n\n"
        f"Developer's summary of what was written:\n{db.current_code}\n\n"
        f"Use read_file() on the files mentioned above to verify the implementation. "
        f"Check only that the brief has been correctly fulfilled — do not review unrelated files or raise issues outside this scope.\n\n"
        f"Your previous feedback on this part:\n{history_text}\n\n"
        f"If an issue you previously raised has been genuinely resolved, do not raise it again. "
        f"Only mark satisfied=true when all issues from the brief are addressed."
    )
    assert result is not None
    db.checker_feedback = result.output.feedback
    db.checker_feedback_history.setdefault(db.current_part_index, []).append(db.checker_feedback)

    if result.output.give_up:
        print(f"\n[CHECKER] Requirement cannot be fulfilled through code generation — accepting best attempt and moving on.")
        logger.message("CHECKER", "SYSTEM", f"Gave up: {db.checker_feedback}")
        db.checker_satisfied = True
        db.completed_code[db.current_part_index] = db.current_code
        if not db.boss_review_mode:
            db.current_part_index += 1
        return

    db.checker_satisfied = result.output.satisfied
    recipient = "MID_MANAGER (approved)" if db.checker_satisfied else "CODER (revision needed)"
    logger.message("CHECKER", recipient,
        f"Satisfied: {db.checker_satisfied}\nFeedback: {db.checker_feedback}"
    )

    if db.checker_satisfied:
        db.completed_code[db.current_part_index] = db.current_code
        if not db.boss_review_mode:
            db.current_part_index += 1


def run_boss(db: SharedDatabase) -> None:
    """Technical review, then client-facing presentation."""
    history = db.part_feedback_history.get(db.current_part_index, [])
    history_text = (
        "\n".join(f"  Attempt {i + 1}: {fb}" for i, fb in enumerate(history))
        if history else "  (no previous feedback — first review of this part)"
    )
    result = run_with_retry(boss_agent.run_sync,
        f"Original requirements: {db.task}\n\n"
        f"Use list_project_files() and read_file() to inspect all project files, "
        f"then verify they meet the requirements as a whole.\n\n"
        f"Previous feedback history:\n{history_text}"
    )
    assert result is not None
    db.boss_satisfied = result.output.satisfied
    db.boss_feedback = result.output.feedback
    logger.message("BOSS", "TECHNICAL_REVIEW",
        f"Satisfied: {db.boss_satisfied}\nGive up: {result.output.give_up}\nFeedback: {db.boss_feedback}"
    )

    if not db.boss_satisfied:
        db.part_feedback_history.setdefault(db.current_part_index, []).append(db.boss_feedback)

        if result.output.give_up:
            safe_idx = min(db.current_part_index, len(db.parts) - 1)
            if safe_idx not in db.completed_code:
                db.completed_code[safe_idx] = db.current_code
            print(f"\n[BOSS] No progress being made on part {safe_idx + 1} — moving on with current code.")
            logger.message("BOSS", "SYSTEM", f"Gave up on part {safe_idx + 1}: {db.boss_feedback}")
            db.boss_satisfied = True
            db.boss_review_mode = False
        else:
            if result.output.part_to_fix is not None:
                db.current_part_index = result.output.part_to_fix
            db.current_part_index = min(db.current_part_index, len(db.parts) - 1)
            db.boss_review_mode = True
            logger.message("BOSS", "MID_MANAGER",
                f"Technical fix needed for part {db.current_part_index + 1}: {db.boss_feedback}"
            )
            return

    # Technically approved — now ask the client
    parts_summary = "\n".join(
        f"  Part {i + 1} ({db.parts[i]}): {len(code)} chars of code"
        for i, code in sorted(db.completed_code.items())
    )
    print(f"\n[BOSS] The project is technically complete. Here's what was built:")
    print(parts_summary)
    print(f"\n[BOSS] Does this match what you ordered? Any changes needed?")
    logger.message("BOSS", "CLIENT", f"Project complete. Summary:\n{parts_summary}")

    client_input = input("\n[YOU] ").strip()
    logger.user_input(client_input)

    file_parts = []
    for name in list_project_files():
        try:
            file_parts.append(f"### {name}\n{read_file(name)}")
        except UnicodeDecodeError:
            file_parts.append(f"### {name}\n[binary file]")
    all_files_content = "\n\n".join(file_parts)
    review = run_with_retry(client_review_agent.run_sync,
        f"Original requirements: {db.task}\n\n"
        f"Parts built:\n{parts_summary}\n\n"
        f"Project files:\n{all_files_content}\n\n"
        f"Client feedback: {client_input}"
    )
    assert review is not None

    db.boss_satisfied = review.output.approved

    if not review.output.approved:
        db.boss_feedback = review.output.fix_instructions
        if review.output.part_to_fix is not None:
            db.current_part_index = min(review.output.part_to_fix, len(db.parts) - 1)
        db.boss_review_mode = True
        logger.message("BOSS", "MID_MANAGER", f"Client requested changes: {db.boss_feedback}")
        print(f"\n[BOSS] Understood. Sending the team back to fix: {db.boss_feedback}")
    else:
        db.boss_review_mode = False
        logger.message("CLIENT", "BOSS", "Project approved.")
        print(f"\n[BOSS] Great! Wrapping up the project.")

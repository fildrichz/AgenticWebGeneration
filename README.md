# Agentic System

A multi-agent pipeline that builds websites from natural language requirements. You describe what you want; a team of AI agents plans, implements, reviews, and iterates until the project is complete.

## How it works

The pipeline runs as a directed graph of 6 agents:

```
boss_intake → leader → mid_manager → coder → checker ─┐
                  ↑                    ↑         │      │
                  └────────────────────┴─────────┘      │
                                                        ↓
                                                       boss
```

| Agent | Role |
|---|---|
| **Boss Intake** | Interviews the client, gathers requirements, confirms scope |
| **Leader** | Breaks the project into 3–5 parts and writes shared architecture decisions |
| **Mid Manager** | Writes precise implementation briefs for the coder |
| **Coder** | Implements the brief — writes files, searches the web, generates images |
| **Checker** | Reviews the written code against the brief; sends back for revision if needed |
| **Boss** | Technical + client-facing final review; approves or sends back for fixes |

### Loop behaviour

- **Coder → Mid Manager**: coder reports blockers (things impossible to implement); mid manager revises the brief
- **Checker → Coder**: checker is not satisfied; coder revises the files
- **Checker → Mid Manager**: checker approves a part; mid manager briefs the next part
- **Boss → Mid Manager**: boss requests fixes; mid manager briefs a targeted revision
- **give_up**: both checker and boss track feedback history and give up on requirements that are fundamentally non-implementable (binary assets, live credentials, etc.), accepting the best attempt and moving on

### Coder tools

The coder agent has access to:
- `write_file` — write code files to `project_output/`
- `read_file` — read previously written files
- `list_project_files` — list all files in the output directory
- `web_search` — search the web via OpenAI's native `web_search_preview`
- `generate_image` — generate images with `gpt-image-1` (saved to `project_output/`)

## Setup

```bash
pip install pydantic-ai openai python-dotenv
```

Create a `.env` file:

```env
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o   # optional, defaults to gpt-4o
```

## Usage

Describe your project in [input.py](input.py) (optional — the intake agent will ask anyway):

```python
TASK = "Create a personal portfolio webpage with a hero section, about me section, skills list, and a contact form"
```

Then run:

```bash
python main.py
```

The intake agent will greet you and ask clarifying questions. Answer them or type something like "start" / "proceed" to skip ahead with what's been gathered.

## Output

| File | Contents |
|---|---|
| `project_output/` | All generated files (HTML, CSS, JS, images, etc.) |
| `project_summary.html` | Overview of all parts and generated file contents |
| `communications.log` | Full inter-agent message log with timestamps |

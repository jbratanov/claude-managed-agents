"""
Financial Analyst with the xlsx Skill.

Builds a polished Excel workbook from a CSV of monthly revenue using
a Managed Agents cloud environment with an attached xlsx skill.
"""

import getpass
import os
import sys
from pathlib import Path

from anthropic import Anthropic

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BETAS = ["managed-agents-2026-04-01"]
MODEL = os.environ.get("MODEL", "claude-haiku-4-5-20251001")
EXPECTED_VENV = ".venv"


# ---------------------------------------------------------------------------
# Environment validation
# ---------------------------------------------------------------------------

def validate_venv() -> None:
    """Raise RuntimeError if not running inside the expected uv-managed venv."""
    python_exe = Path(sys.executable)
    python_prefix = Path(sys.prefix)
    if EXPECTED_VENV not in python_exe.parts and EXPECTED_VENV not in python_prefix.parts:
        raise RuntimeError(
            "Select the Jupyter kernel 'Managed Agents Labs (.venv)' before running "
            "this script. From the repo root, run ./setup_uv.sh once to create and "
            "register it."
        )
    print("Using uv environment:", sys.prefix)


# ---------------------------------------------------------------------------
# API key setup
# ---------------------------------------------------------------------------

def configure_api_key() -> None:
    """Prompt for the Anthropic API key when it is not already set."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        os.environ["ANTHROPIC_API_KEY"] = getpass.getpass(
            "Enter your Anthropic API key: "
        ).strip()
    print("ANTHROPIC_API_KEY configured for this session.")
    print("Lab 8 will create its own data-science environment below.")


# ---------------------------------------------------------------------------
# Cloud environment
# ---------------------------------------------------------------------------

def create_environment(client: Anthropic):
    """Create a dedicated cloud environment with pandas, numpy, and matplotlib."""
    env = client.beta.environments.create(
        name="financial-analyst-data",
        config={
            "type": "cloud",
            "packages": {
                "pip": ["pandas==2.2.0", "numpy", "matplotlib"],
            },
            "networking": {"type": "unrestricted"},
        },
        betas=BETAS,
    )
    print("env.id =", env.id)
    return env


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

def create_agent(client: Anthropic):
    """Create the Financial Analyst agent with the xlsx skill attached."""
    agent = client.beta.agents.create(
        name="Financial Analyst",
        model=MODEL,
        system=(
            "You are a financial analyst. Produce clean, professional Excel "
            "workbooks. Always use the xlsx skill for spreadsheet output. "
            "Place all deliverables in /mnt/session/outputs/."
        ),
        tools=[{"type": "agent_toolset_20260401"}],
        skills=[{"type": "anthropic", "skill_id": "xlsx"}],
        betas=BETAS,
    )
    print("agent.id =", agent.id)
    return agent


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

def create_session(client: Anthropic, agent, env):
    """Upload revenue.csv and mount it into a new session."""
    csv_path = Path(__file__).parent / "revenue.csv"
    csv_file = client.beta.files.upload(file=csv_path, betas=BETAS)
    print("file.id  =", csv_file.id)

    session = client.beta.sessions.create(
        agent={"type": "agent", "id": agent.id, "version": agent.version},
        environment_id=env.id,
        resources=[
            {
                "type": "file",
                "file_id": csv_file.id,
                "mount_path": "/revenue.csv",
            }
        ],
        title="Revenue summary workbook",
        betas=BETAS,
    )
    print("session.id =", session.id)
    return session


# ---------------------------------------------------------------------------
# Agent task
# ---------------------------------------------------------------------------

ANALYSIS_PROMPT = (
    "Analyze /mnt/session/uploads/revenue.csv and build a polished Excel "
    "workbook. Include a 'Summary' sheet with monthly revenue, "
    "cost, margin, and margin % columns, a 'Totals' row, and "
    "month-over-month growth %. Add a column chart of revenue "
    "by month and a line chart of margin %. Format headers, "
    "currency, and percentages cleanly. Save the workbook to "
    "/mnt/session/outputs/revenue_summary.xlsx."
)


def run_analysis(client: Anthropic, session) -> None:
    """Stream the agent task and print tool use and text events."""
    with client.beta.sessions.events.stream(session.id, betas=BETAS) as stream:
        client.beta.sessions.events.send(
            session.id,
            events=[
                {
                    "type": "user.message",
                    "content": [{"type": "text", "text": ANALYSIS_PROMPT}],
                }
            ],
            betas=BETAS,
        )
        for event in stream:
            if event.type == "agent.tool_use":
                print(f"\n[tool: {event.name}]")
            elif event.type == "agent.message":
                for block in event.content:
                    if block.type == "text":
                        print(block.text, end="", flush=True)
            elif event.type == "session.status_idle":
                print("\n--- session idle ---")
                break


# ---------------------------------------------------------------------------
# File retrieval
# ---------------------------------------------------------------------------

def download_workbook(client: Anthropic, session) -> None:
    """Download the produced xlsx from the session to the local outputs/ folder."""
    sys.path.insert(0, str(Path(__file__).parent.parent / "shared"))
    from session_files import wait_for_session_file  # noqa: PLC0415

    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)

    output_file = wait_for_session_file(
        client, session.id, "revenue_summary.xlsx", betas=BETAS
    )
    local_path = out_dir / output_file.filename
    client.beta.files.download(output_file.id).write_to_file(str(local_path))
    print("saved:", local_path)


# ---------------------------------------------------------------------------
# Cost estimate
# ---------------------------------------------------------------------------

def print_cost(client: Anthropic, session) -> None:
    """Print a list-price cost estimate for the session."""
    sys.path.insert(0, str(Path(__file__).parent.parent / "shared"))
    from cost_meter import print_sessions_cost  # noqa: PLC0415

    print_sessions_cost(client, [session.id], MODEL, betas=BETAS)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    """Run the full financial analyst pipeline end-to-end."""
    validate_venv()
    configure_api_key()

    assert os.environ.get("ANTHROPIC_API_KEY"), "Set ANTHROPIC_API_KEY first."

    client = Anthropic()
    print("SDK ready, model:", MODEL)

    env = create_environment(client)
    agent = create_agent(client)
    session = create_session(client, agent, env)
    run_analysis(client, session)
    download_workbook(client, session)
    print_cost(client, session)


if __name__ == "__main__":
    main()

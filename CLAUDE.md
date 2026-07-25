# investment-ai-pipeline

## Code persistence convention (applies to all agents)
All agent logic must be implemented as persistent, version-controlled Python files — never executed as throwaway inline/one-off code. This applies to every agent in this pipeline (Market Data, Data Engineer, Analytics, and any future agent).

- Each agent's implementation lives under `scripts/`, named after the agent (e.g. `scripts/market_data_agent.py`).
- If an agent's logic grows complex enough to warrant separation, organize as a package instead (e.g. `scripts/market_data/` with submodules) — a single file is acceptable while scope stays small.
- Scripts must be runnable standalone (`python scripts/<agent>.py`) and callable with parameters for their different modes.
- Dependencies are tracked in a root-level `requirements.txt` so scripts stay reproducible outside a Claude Code session.

## SQL persistence (extends code persistence convention)
Any DDL/DML beyond simple ad-hoc queries must be saved as versioned .sql files under sql/,
not run only as one-off MCP tool calls. This applies alongside the Python persistence rule above.

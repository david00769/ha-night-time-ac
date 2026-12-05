# Night time AC: agent rules

A Home Assistant blueprint that keeps a room at or below a temperature limit overnight
and keeps its air conditioner off, and quiet, the rest of the time.

## Working on this repository

- The maintainer commits directly to `main`; outside contributions come as pull requests.
- Keep the repository publishable: no secrets, real addresses, exported Home Assistant
  storage, personal data, or paths from anyone's machine.
- If this checkout sits inside a private workspace, that workspace's own agent rules apply
  as well: look for an `AGENTS.md` in the directories above this repository.

## This project

- Tests: `uv run --group dev pytest` (see `README.md`, "Development and tests").
- The blueprint is the product: document every input in `README.md` when it changes.
- Licensed MIT; see `LICENSE`.

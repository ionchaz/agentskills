# CLAUDE.md

This file provides guidance to Claude Code and other AI assistants when working in this repository.

## Project Overview

**Agent Skills** is an open format (maintained by Anthropic) for giving AI agents specialized capabilities through `SKILL.md` files. Skills are self-contained folders of instructions, scripts, and resources that agents discover and use on demand.

This repository contains:
- **Specification** — The Agent Skills format definition
- **Documentation site** (`docs/`) — The agentskills.io website, built with Mintlify
- **Reference library** (`skills-ref/`) — A Python SDK for validating and parsing skills

## Repository Structure

```
agentskills/
├── docs/                         # Documentation site (Mintlify)
│   ├── docs.json                 # Mintlify config, navigation, theme
│   ├── home.mdx                  # Landing page
│   ├── what-are-skills.mdx       # Conceptual overview
│   ├── specification.mdx         # Full format specification
│   ├── skill-creation/           # Guides for skill authors
│   │   ├── optimizing-descriptions.mdx
│   │   ├── evaluating-skills.mdx
│   │   └── using-scripts.mdx
│   ├── client-implementation/    # Guides for agent integrators
│   │   └── adding-skills-support.mdx
│   ├── snippets/                 # Shared MDX components (LogoCarousel.jsx)
│   └── images/logos/             # Partner logos (SVG, light/dark variants)
├── skills-ref/                   # Python reference library
│   ├── src/skills_ref/
│   │   ├── cli.py                # CLI entry point (validate, read-properties, to-prompt)
│   │   ├── models.py             # SkillProperties dataclass
│   │   ├── parser.py             # YAML frontmatter parser
│   │   ├── validator.py          # Validation logic
│   │   ├── prompt.py             # XML prompt generation
│   │   └── errors.py             # ParseError, ValidationError
│   ├── tests/                    # pytest test suite
│   ├── pyproject.toml            # Package metadata and dependencies
│   └── CLAUDE.md                 # skills-ref-specific guidance
├── .claude/
│   ├── settings.json             # Claude Code hooks config
│   └── hooks/session-start.sh   # Checks for Mintlify CLI at session start
├── package.json                  # npm scripts (wraps `mint dev`)
├── CONTRIBUTING.md               # Contribution guidelines
└── LICENSE                       # Apache 2.0
```

## Development Workflows

### Documentation Site

The docs site lives in `docs/` and is built with [Mintlify](https://mintlify.com/).

```bash
# Run the local dev server (from the repo root)
npm run dev
# Preview at http://localhost:3000

# Or directly from docs/
cd docs && npx mint dev
```

**Key files:**
- `docs/docs.json` — Navigation structure, theme, redirects. Add new pages here under `navigation.pages`.
- Adding a page: create a `.mdx` file in `docs/`, then add its name (without extension) to `navigation.pages` in `docs.json`.
- Deployment is automatic on push to `main`.
- If you get a 404 in local preview, ensure you are running `mint dev` from the directory containing `docs.json` (i.e., `docs/`).

### Reference Library (`skills-ref/`)

The reference library is a Python package managed with [uv](https://docs.astral.sh/uv/).

```bash
cd skills-ref

# Install dependencies
uv sync

# Run tests
uv run pytest

# Format and lint
uv run ruff format .
uv run ruff check --fix .

# Use the CLI
uv run skills-ref validate path/to/skill
uv run skills-ref read-properties path/to/skill
uv run skills-ref to-prompt path/to/skill-a path/to/skill-b
```

**Requirements:** Python >=3.11, uv.

## The Agent Skills Format

### Skill Structure

```
skill-name/          # Directory name must match the name field in SKILL.md
├── SKILL.md          # Required
├── scripts/          # Optional: executable code
├── references/       # Optional: additional documentation
└── assets/           # Optional: templates, images, data files
```

### SKILL.md Frontmatter

```yaml
---
name: skill-name          # Required. 1-64 chars. Lowercase letters, digits, hyphens only.
                          # Must not start/end with hyphen or contain consecutive hyphens.
                          # Must match the parent directory name.
description: "..."        # Required. 1-1024 chars. Describe what and when.
license: Apache-2.0       # Optional
compatibility: "..."      # Optional. 1-500 chars. Environment requirements.
metadata:                 # Optional. Arbitrary key-value pairs.
  author: example-org
  version: "1.0"
allowed-tools: "Bash(git:*) Read"  # Optional (experimental). Space-delimited.
---
```

### Progressive Disclosure Model

Skills are loaded in three tiers to minimize token cost:
1. **Catalog** (session start) — Only `name` + `description` (~50-100 tokens per skill)
2. **Instructions** (on activation) — Full `SKILL.md` body (<5000 tokens recommended)
3. **Resources** (on demand) — Files in `scripts/`, `references/`, `assets/`

Keep `SKILL.md` under 500 lines. Move detailed reference material to separate files.

## Key Conventions

### Specification Changes
- The spec has a high bar for additions. Every new field adds complexity all implementors must support.
- Proposals go in GitHub Discussions first, not Issues.
- Issues are for concrete bugs only.

### AI Contributions
- Any AI assistance used in a contribution **must be disclosed** in the PR or issue.
- Include extent of use (e.g., "written primarily by Claude Code").
- Undisclosed AI assistance may result in closure of the PR.

### Contributions Not Currently Accepted
- Code contributions to `skills-ref/` (feedback welcome via Issues/Discussions)
- Skill submissions (no community directory yet)
- Major architectural changes

### Logo/Ecosystem Additions
When adding a partner logo to `docs/snippets/LogoCarousel.jsx`:
1. Add SVG files (light + dark variants) under `docs/images/logos/<name>/`
2. Add an entry to the `LogoCarousel` array in `LogoCarousel.jsx`
3. Product must be publicly available and actively supporting skills (no "intent to support")

### Licensing
- Code and spec: Apache 2.0
- Documentation: CC-BY-4.0

## Reference Library Architecture

| Module | Responsibility |
|--------|---------------|
| `parser.py` | Parse YAML frontmatter from `SKILL.md`. Returns `(dict, str)` — metadata and body. Accepts both `SKILL.md` and `skill.md` (case-insensitive). |
| `validator.py` | Validate parsed metadata against spec constraints. Returns a list of error strings. |
| `models.py` | `SkillProperties` dataclass representing parsed skill metadata. |
| `prompt.py` | Generate `<available_skills>` XML block for agent system prompts. |
| `cli.py` | Click-based CLI wrapping the above modules. |

The `validate()` function in `validator.py` is the primary public API for skill validation. The `read_properties()` function in `parser.py` parses without full validation. Both are exported from `skills_ref.__init__`.

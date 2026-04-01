# Alfred Translate

Translate text in Alfred using Google, OpenAI, and Claude.

The workflow supports:
- **All-model mode** (show translations from all enabled providers)
- **Direct provider modes** (Google only, OpenAI only, Claude only)
- **Automatic two-way translation** between two configured languages

## Features

- Auto-detect source language and translate to the other language in your language pair.
- Copy selected translation to clipboard with `Enter`.
- Show Large Type with `Cmd+Enter`.
- Provider-specific result icons.
- Model name shown in subtitle for OpenAI/Claude results.
- Claude model fallback chain for compatibility.
- No API keys stored in workflow settings files.

## Keywords

- `keyword` variable (configured in workflow settings): all-model translation mode
- `keyword_base` variable (configured in workflow settings): direct provider mode group
- `tgt`: direct Google Translate
- `toai`: direct OpenAI
- `tcl`: direct Claude

> Note: `tgt`, `toai`, and `tcl` are fixed direct keywords.

## Configuration

In workflow settings:
- `keyword`: main keyword for all-model mode
- `keyword_base`: keyword group used by direct mode entries
- `target_language`: language A (for example `en`)
- `base_language`: language B (for example `nb`)

The workflow detects input language and translates to the opposite language in the pair.

## Environment Variables

Required for AI providers:
- `OPENAI_API_KEY`
- `CLAUDE_API_KEY` or `ANTHROPIC_API_KEY`

Optional:
- `OPENAI_MODEL` (default: `gpt-5.4-nano`)
- `CLAUDE_MODEL` (if not set, workflow tries a compatible fallback chain)
- `MIN_AI_CHARS` (default: `10`)
- `MIN_AI_LAST_TOKEN_LEN` (default: `3`)

Example (`~/.zshrc`):

```bash
export OPENAI_API_KEY="your_openai_key"
export CLAUDE_API_KEY="your_claude_key"
export OPENAI_MODEL="gpt-5.4-nano"
```

Then:

```bash
source ~/.zshrc
```

Restart Alfred after updating environment variables.

## Notes

- Google uses an unofficial public endpoint.
- OpenAI supports both newer and older Python SDK interfaces in this workflow.
- Claude tries multiple model IDs if a configured model is unavailable.

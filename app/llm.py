"""Optional LLM fallback for rule texts the deterministic compiler cannot fully read.

Enabled only when ANTHROPIC_API_KEY is set. Filled in below.
"""
import os


def enabled() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


async def compile_rule(text: str):
    return None

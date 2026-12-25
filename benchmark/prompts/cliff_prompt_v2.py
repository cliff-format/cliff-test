"""Example-driven prompts for the current CLIFF version."""

from ..paths import SPEC_EXAMPLES_DIR
from ..util import read_text
from .cliff_rules import build_normative_rules

CLIFF_FACTS = build_normative_rules()
CLIFF_TASK_RULES = """CLIFF entry checks
Preserve each source, context, reference and format declaration.
Write the translated target before the status field."""
EXAMPLE_PATH = SPEC_EXAMPLES_DIR / "hud.zh-CN.cliff"
EXAMPLES = read_text(EXAMPLE_PATH) if EXAMPLE_PATH.exists() else ""

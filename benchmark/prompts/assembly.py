"""Prompt assembly with component-level token accounting.

Every prompt is built from labelled blocks, and every block is measured. That
is what makes dimensions 1 and 2 answerable without extra model calls: the
report can subtract the specification block, the format notes or the glossary
from any measured prompt and state the difference exactly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..formats.registry import get_format
from ..metrics.tokens import PromptBudget, Tokenizer
from ..paths import SPEC_FILE
from ..providers.base import Message
from ..util import read_text
from . import cliff_prompt_v2, cliff_rules, templates
from .spec_digest import build_grammar_plus

if TYPE_CHECKING:  # pragma: no cover - typing only
    from cliff_format import CliffDocument

TRANSLATION_COMPONENTS = (
    "system.role",
    "task.rules",
    "format.notes",
    "spec.digest",
    "spec.reference",
    "policy.terminology",
    "glossary.workflow",
    "context.hint",
    "glossary",
    "cliff.edit_safety",
    "cliff.examples",
    "cliff.answer_reminder",
    "document",
)
INSTRUCTION_COMPONENTS = ("spec.digest", "format.notes", "cliff.examples")

# The digest uses the current ABNF, examples add the HUD fixture and
# the spec style uses a short list of field scopes and editing rules.
PROMPT_STYLES = ("digest", "examples", "spec")
DEFAULT_PROMPT_STYLE = "spec"


@dataclass
class PromptBundle:
    """A ready-to-send prompt plus its measured cost."""

    system: str
    user: str
    budget: PromptBudget
    hint: dict[str, Any] = field(default_factory=dict)

    def messages(self) -> list[Message]:
        """Chat messages for a provider."""
        return [Message("system", self.system), Message("user", self.user)]

    @property
    def total_tokens(self) -> int:
        """Total prompt tokens."""
        return self.budget.total

    def tokens_without_format_instructions(self) -> int:
        """Prompt tokens if the CLIFF digest and format notes were removed."""
        return self.budget.without(*INSTRUCTION_COMPONENTS)


def build_translation_prompt(
    *,
    document_text: str,
    format_id: str,
    tokenizer: Tokenizer,
    source_language: str,
    target_language: str,
    arm: str = "context",
    spec_location: str = "split",
    spec_reference: bool = True,
    glossary_text: str = "",
    policy_fragment: str = "",
    allow_glossary_output: bool = False,
    workflow_style: str = "appendix",
    prompt_style: str = DEFAULT_PROMPT_STYLE,
    document: CliffDocument | None = None,
    references: dict[str, str] | None = None,
) -> PromptBundle:
    """Assemble the translation prompt for one file in one format and arm.

    ``prompt_style`` selects how much CLIFF specification the prompt carries; see
    ``PROMPT_STYLES``. It affects CLIFF only - the other formats never had a
    specification block - so only an experiment that runs both styles can say what
    the specification text was buying.
    """
    if prompt_style not in PROMPT_STYLES:
        raise ValueError(f"prompt_style must be one of {', '.join(PROMPT_STYLES)}")
    spec = get_format(format_id)
    budget = PromptBudget(tokenizer=tokenizer.name)

    example_driven = prompt_style == "examples" and format_id == "cliff"
    spec_driven = prompt_style == "spec" and format_id == "cliff"
    carries_own_rules = example_driven or spec_driven
    notes = "" if carries_own_rules else templates.FORMAT_NOTES.get(format_id, "")
    digest = build_grammar_plus() if format_id == "cliff" and not carries_own_rules else ""
    system_digest = ""
    user_digest = ""
    if digest:
        if spec_location == "user":
            user_digest = digest
        elif spec_location == "split":
            marker = "\n\n--- SPEC SUPPLEMENT ---"
            if marker in digest:
                head, tail = digest.split(marker, 1)
                system_digest = head.strip()
                user_digest = ("--- SPEC SUPPLEMENT ---" + tail).strip()
            else:
                system_digest = digest
        else:
            system_digest = digest
    if example_driven:
        system_digest = cliff_prompt_v2.CLIFF_FACTS
    elif spec_driven:
        system_digest = cliff_rules.build_normative_rules()

    system_parts = [templates.SYSTEM_ROLE]
    if system_digest:
        system_parts.append(system_digest)
    if notes:
        system_parts.append(notes)
    system = "\n\n".join(system_parts)
    budget.add("system.role", "system", templates.SYSTEM_ROLE, tokenizer)
    if system_digest:
        budget.add("spec.digest", "system", system_digest, tokenizer)
    if user_digest:
        budget.add("spec.digest", "user", user_digest, tokenizer)
    budget.add("format.notes", "system", notes, tokenizer)

    blocks: list[str] = []
    if user_digest:
        blocks.append(user_digest)
    rules = templates.TASK_RULES.format(
        source_language=source_language,
        target_language=target_language,
    )
    output_rules = (
        templates.OUTPUT_RULES_BILINGUAL
        if spec.bilingual
        else templates.OUTPUT_RULES_MONOLINGUAL.format(target_language=target_language)
    )
    workflow_enabled = format_id == "cliff" and allow_glossary_output
    workflow_block = templates.GLOSSARY_WORKFLOW if workflow_enabled else ""
    deliverable_enabled = workflow_enabled

    rules_block = f"{rules}\n\n{output_rules}"
    if example_driven:
        # The generic task rules still apply (output shape, placeholders, register);
        # these verbs are added because CLIFF's `target`/`status` work is specific.
        rules_block = f"{rules_block}\n\n{cliff_prompt_v2.CLIFF_TASK_RULES}"
    if deliverable_enabled and workflow_style in {"deliverable", "front"}:
        rules_block = f"{rules_block}\n\n{templates.GLOSSARY_DELIVERABLE}"
    if format_id == "cliff" and document is not None:
        entry_count = sum(len(group.entries) for group in document.groups)
        group_count = len(document.groups)
        rules_block = (
            f"{rules_block}\n\n"
            f"The file below contains {entry_count} entries in {group_count} sections."
        )
    blocks.append(rules_block)
    budget.add("task.rules", "user", rules_block, tokenizer)

    if workflow_block and workflow_style == "front":
        blocks.append(workflow_block)

    if policy_fragment:
        blocks.append(policy_fragment)
    budget.add("policy.terminology", "user", policy_fragment, tokenizer)

    if workflow_block and workflow_style != "front":
        blocks.append(workflow_block)
    budget.add("glossary.workflow", "user", workflow_block, tokenizer)

    context_hint = templates.CONTEXT_HINT if arm == "context" else ""
    if context_hint:
        blocks.append(context_hint)
    budget.add("context.hint", "user", context_hint, tokenizer)

    glossary_block = ""
    if glossary_text:
        glossary_block = (
            f"{templates.GLOSSARY_HEADER}\n\n{glossary_text}\n{templates.GLOSSARY_FOOTER}"
        )
        blocks.append(glossary_block)
    budget.add("glossary", "user", glossary_block, tokenizer)

    if example_driven:
        # The examples replace both the specification text and the edit-safety
        # reminder: `CLIFF_TASK_RULES` already carries the identifier and layout
        # verbs, and `CLIFF_SHAPE_EXAMPLES` shows the constructs they describe.
        examples = cliff_prompt_v2.EXAMPLES
        if not examples:
            raise ValueError("missing CLIFF 1.2 example")
        blocks.append(examples)
        budget.add("cliff.examples", "user", examples, tokenizer)
    elif spec_reference and format_id == "cliff" and not carries_own_rules and SPEC_FILE.exists():
        full_spec = read_text(SPEC_FILE)
        spec_ref = (
            "===== REFERENCE: FULL CLIFF SPECIFICATION =====\n"
            "Before writing the answer, consult the relevant sections of this "
            "full specification. For long files or dense context this is "
            "required.\n\n" + full_spec
        )
        blocks.append(spec_ref)
        budget.add("spec.reference", "user", spec_ref, tokenizer)

    if format_id == "cliff" and not example_driven and not spec_driven:
        blocks.append(templates.CLIFF_EDIT_SAFETY)
        budget.add("cliff.edit_safety", "user", templates.CLIFF_EDIT_SAFETY, tokenizer)

    if spec_driven:
        # The third injection of the marker rule, and the one with recency: it is the
        # last thing in the user message before the file, so it is what the model has
        # read most recently when it starts writing. See CLIFF_ANSWER_REMINDER.
        #
        # Scoped to the shipped style on purpose. The `examples` style is the baseline
        # every recorded CLIFF comparison was measured against, and adding a reminder
        # to it would change that baseline silently; the recorded deployment run's
        # numbers would stop being comparable to a fresh one.
        blocks.append(templates.CLIFF_ANSWER_REMINDER)
        budget.add("cliff.answer_reminder", "user", templates.CLIFF_ANSWER_REMINDER, tokenizer)

    document_block = f"{templates.DOCUMENT_HEADER}\n\n{document_text}"
    blocks.append(document_block)
    budget.add("document", "user", document_block, tokenizer)

    user = "\n\n".join(block for block in blocks if block).strip() + "\n"
    return PromptBundle(
        system=system,
        user=user,
        budget=budget,
        hint={
            "format": format_id,
            "arm": arm,
            "document": document,
            "references": references or {},
        },
    )


def build_judge_prompt(
    *,
    source: str,
    target: str,
    reference: str | None,
    context: str | None,
    source_language: str,
    target_language: str,
) -> list[Message]:
    """Assemble a GEMBA-MQM style evaluation prompt for one segment."""
    lines = [
        templates.JUDGE_TASK,
        "",
        f"Source language: {source_language}",
        f"Target language: {target_language}",
        f"Source: {source}",
    ]
    if context:
        lines.append(f"Translation brief: {context}")
    if reference:
        lines.append(f"Human reference translation: {reference}")
    lines.append(f"Translation to evaluate: {target}")
    return [Message("system", templates.JUDGE_SYSTEM), Message("user", "\n".join(lines))]

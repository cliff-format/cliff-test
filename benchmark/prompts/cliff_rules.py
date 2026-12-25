"""CLIFF 1.2 rules shared by translation, editing and prompt accounting."""

from .templates import CLIFF_12

INTRO = CLIFF_12

SCOPES = {
    "header": "namespace clan source-language target-language version variant "
    "format title info standard dependency",
    "group": "format context type emotion max-width",
    "entry": "format source target type emotion status context max-width reference reviewer",
}


def build_normative_rules() -> str:
    fields = "\n".join(f"{scope}: {keys}" for scope, keys in SCOPES.items())
    return (
        f"{INTRO}\n\nFields by scope\n{fields}\n"
        "Preserve identifiers byte for byte. Names are case-sensitive. "
        "Return one `cliff-file`, from its version line to its last field."
    )

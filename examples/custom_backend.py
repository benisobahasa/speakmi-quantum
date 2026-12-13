"""Plug in your own rewriting model (for example a local LLM). Proposals are always gated.

The backend receives text in which every protected token is a placeholder such as ``⟦0⟧``. It
must return text that keeps every placeholder exactly once. The fidelity engine then checks the
result; a rejected proposal silently falls back to the rule-based text.
"""

from speakmi_quantum import TransformOptions, transform_text
from speakmi_quantum.rewrite import CallableBackend


def my_local_model(masked: str) -> str:
    # Replace this with a call to a model running on your own machine.
    return masked.replace("complex numbers", "numbers that can be complex")


backend = CallableBackend(my_local_model, name="demo")
text = "The amplitudes α and β are complex numbers, and |α|^2 + |β|^2 = 1."
view = transform_text(text, TransformOptions(views=("plain",), backend=backend)).passages[0].view("plain")
print(view.generated_by, "->", view.body)

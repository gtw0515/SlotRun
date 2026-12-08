def build_prompt(sample, *, prefix):
    return f"[{prefix}] {sample.upper()}"


entry = build_prompt


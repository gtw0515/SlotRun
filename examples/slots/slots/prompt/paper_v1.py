def build_prompt(sample, *, prefix):
    return f"{prefix}: {sample}"


entry = build_prompt


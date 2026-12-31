def normalize_grader_name(name: str) -> str:
    """Use the same spelling rules for cases, registry lookups and saved scores."""
    if not isinstance(name, str):
        raise TypeError("Grader name must be a string")

    normalized = name.strip().lower()

    if not normalized:
        raise ValueError("Grader name cannot be blank")

    return normalized

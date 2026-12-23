import difflib


def normalize_config(text: str) -> str:
    """Normalize line endings and trailing whitespace for clean config diffs."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").splitlines()
    return "\n".join(line.rstrip() for line in lines)


def compute_diff(
    previous_config: str,
    proposed_config: str,
    from_label: str = "running-config",
    to_label: str = "intended-config",
) -> tuple[str, dict]:
    """
    Compute a unified diff and summary stats between previous and proposed configs.
    Returns (unified_diff_text, stats_dict).
    """
    prev_norm = normalize_config(previous_config)
    prop_norm = normalize_config(proposed_config)
    prev_lines = prev_norm.splitlines()
    prop_lines = prop_norm.splitlines()

    unified = list(
        difflib.unified_diff(
            prev_lines,
            prop_lines,
            fromfile=from_label,
            tofile=to_label,
            lineterm="",
            n=3,
        )
    )
    added = sum(1 for line in unified if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in unified if line.startswith("-") and not line.startswith("---"))

    stats = {
        "added": added,
        "removed": removed,
        "has_changes": added > 0 or removed > 0,
        "total_previous_lines": len(prev_lines),
        "total_proposed_lines": len(prop_lines),
    }
    return "\n".join(unified), stats


def compute_side_by_side(previous_config: str, proposed_config: str) -> list[dict]:
    """Build structured side-by-side diff rows for the frontend diff viewer."""
    prev_lines = normalize_config(previous_config).splitlines()
    prop_lines = normalize_config(proposed_config).splitlines()

    matcher = difflib.SequenceMatcher(None, prev_lines, prop_lines)
    rows: list[dict] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                rows.append(
                    {
                        "type": "equal",
                        "left_num": i1 + offset + 1,
                        "left_text": prev_lines[i1 + offset],
                        "right_num": j1 + offset + 1,
                        "right_text": prop_lines[j1 + offset],
                    }
                )
        elif tag == "replace":
            max_len = max(i2 - i1, j2 - j1)
            for offset in range(max_len):
                has_left = i1 + offset < i2
                has_right = j1 + offset < j2
                rows.append(
                    {
                        "type": "replace" if (has_left and has_right) else ("delete" if has_left else "insert"),
                        "left_num": i1 + offset + 1 if has_left else None,
                        "left_text": prev_lines[i1 + offset] if has_left else "",
                        "right_num": j1 + offset + 1 if has_right else None,
                        "right_text": prop_lines[j1 + offset] if has_right else "",
                    }
                )
        elif tag == "delete":
            for offset in range(i2 - i1):
                rows.append(
                    {
                        "type": "delete",
                        "left_num": i1 + offset + 1,
                        "left_text": prev_lines[i1 + offset],
                        "right_num": None,
                        "right_text": "",
                    }
                )
        elif tag == "insert":
            for offset in range(j2 - j1):
                rows.append(
                    {
                        "type": "insert",
                        "left_num": None,
                        "left_text": "",
                        "right_num": j1 + offset + 1,
                        "right_text": prop_lines[j1 + offset],
                    }
                )
    return rows

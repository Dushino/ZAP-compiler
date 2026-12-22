
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Parser for ld65 linker configuration files.

Extracts memory area definitions (start, size) and segment-to-memory mappings
so the ZAP compiler can automatically determine zero-page budget from the
target platform's linker config.
"""

import operator
import re


class CfgParseError(Exception):
    """Raised when the linker config file cannot be parsed."""
    pass


def parse_ld65_cfg(filepath: str) -> dict:
    """Parse an ld65 linker config file and return structured data.

    Returns a dict with:
        'memory': {name: {'start': int|None, 'size': int|None, ...}, ...}
        'segments': {name: {'load': str, 'type': str, ...}, ...}
        'zp_start': int|None   — resolved start address of ZP memory area
        'zp_size':  int|None   — resolved size of ZP memory area
    """
    try:
        with open(filepath, encoding='utf-8-sig', errors='replace') as f:     # (ld65 takes any bytes in comments)
            text = f.read()
    except FileNotFoundError:
        raise CfgParseError(f"Linker config file not found: {filepath}")
    except OSError as e:
        raise CfgParseError(f"Cannot read linker config file '{filepath}': {e.strerror}")

    # Strip comments (# ... to end of line, but not inside quotes)
    text = _strip_comments(text)

    memory = _parse_block(text, "MEMORY")
    segments = _parse_block(text, "SEGMENTS")

    # Resolve: find which memory area the ZEROPAGE segment loads from
    zp_start = None
    zp_size = None

    zp_mem_name = None
    for seg_name, seg_attrs in segments.items():
        if seg_name.upper() == "ZEROPAGE":
            zp_mem_name = seg_attrs.get("load")
            break

    if zp_mem_name in memory:
        # (a value that is no number, for example one with a symbol of ld65, cannot be used)
        start = memory[zp_mem_name].get("start")
        zp_start = start if isinstance(start, int) else None

    return {
        "memory": memory,
        "segments": segments,
        "zp_start": zp_start,
    }


def _strip_comments(text: str) -> str:
    """Remove # comments from ld65 config text, preserving quoted strings."""
    return re.sub(r'("[^"\n]*")|#[^\n]*', r'\1', text)        # (a comment: the group is empty)


def _parse_block(text: str, block_name: str) -> dict:
    """Parse a named block (MEMORY, SEGMENTS) from ld65 config text.

    Returns {entry_name: {attr: value, ...}, ...}.
    """
    # Find block: BLOCK_NAME { ... }
    pattern = re.compile(
        rf'\b{block_name}\s*\{{([^}}]*)\}}',
        re.IGNORECASE | re.DOTALL
    )
    match = pattern.search(text)
    if not match:
        return {}

    body = match.group(1)
    entries = {}

    # Split on semicolons to get individual entries: NAME: attr = val, attr = val, ...  (text without : or = is left out, it could
    # replace an entry or an attribute of the same name)
    for entry_text in body.split(';'):
        name, colon, attrs_text = entry_text.partition(':')
        if not colon:
            continue
        name = name.strip()

        attrs = {}
        # Parse comma-separated key=value pairs
        for part in attrs_text.split(','):
            key, equals, val = part.partition('=')
            if not equals:
                continue
            key, val = key.strip().lower(), val.strip()

            # Try to resolve as integer
            resolved = _try_resolve_int(val)
            if resolved is not None:
                attrs[key] = resolved
            else:
                # Store as string (strip quotes if present)
                attrs[key] = val.strip('"')

        entries[name] = attrs

    return entries


def _try_resolve_int(val: str) -> int | None:
    """Try to resolve a value as an integer.

    Handles: $XXXX (hex), 0xXXXX (hex), decimal.
    Returns None for expressions containing symbols like %S.
    """
    val = val.strip()

    # One - or + of two numbers (a symbol of ld65, %S, %O …, is no number); a longer expression is not computed
    for sign, combine in (('-', operator.sub), ('+', operator.add)):
        if sign in val:
            parts = [_try_resolve_int(part) for part in val.split(sign)]
            return combine(*parts) if len(parts) == 2 and None not in parts else None

    # $XXXX hex
    m = re.match(r'^\$([0-9a-fA-F]+)$', val)
    if m:
        return int(m.group(1), 16)

    # 0xXXXX hex
    if val.lower().startswith('0x'):
        try:
            return int(val, 16)
        except ValueError:
            return None

    # Plain decimal
    try:
        return int(val)
    except ValueError:
        return None

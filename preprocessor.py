
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


#!/usr/bin/env python3
"""Preprocessor for handling conditional compilation directives."""

from errors import CompileError


class PreprocessorError(CompileError):
    def __init__(self, message: str, line: int = 0, col: int = 1):
        """Create a preprocessor-specific error with line/column info."""
        super().__init__(message, line=line, col=col)


class Preprocessor:
    def __init__(self, predefined_symbols: set[str] | None = None):
        """Initialize the preprocessor with optional predefined symbols."""
        self.defined_symbols: set[str] = predefined_symbols.copy() if predefined_symbols else set()
    
    def process(self, source: str) -> tuple[str, set[str]]:
        """Process conditional directives and return filtered source and symbols.

        Preserves a mapping of kept line numbers for later diagnostics.
        """
        lines = source.split('\n')
        output_lines = []
        kept_line_numbers: list[int] = []
        
        # Stack to track nested conditionals: (is_active, has_matched, start_line); has_matched
        # is None for a conditional of ca65 (.if, .ifblank ... in an ASM block), which stays
        # in the text with its .else and .endif
        # is_active: whether we're currently including code
        # has_matched: whether any branch in this if/elif/else chain has matched
        # start_line: 1-based line number of the opening .ifdef/.ifndef
        cond_stack: list[tuple[bool, bool | None, int]] = [(True, False, 0)]
        
        i = 0
        while i < len(lines):
            line = lines[i]
            # Directive without a comment and with single spaces ('.ifdef x', '.else')
            stripped = ' '.join(line.split(';', 1)[0].split()).lower()
            # Check for directives
            if stripped.startswith('.define '):
                if cond_stack[-1][0]:  # only process if active
                    parts = line.strip().split()
                    if len(parts) >= 2:
                        symbol = parts[1].strip().upper()
                        if symbol in self.defined_symbols:
                            col = line.upper().find(symbol)
                            raise PreprocessorError(f"Symbol '{symbol}' already defined", line=i + 1, col=(col + 1) if col != -1 else 1)
                        self.defined_symbols.add(symbol)
                i += 1
                continue
            
            if stripped.startswith('.undef '):
                if cond_stack[-1][0]:  # only process if active
                    parts = line.strip().split(None, 1)
                    if len(parts) >= 2:
                        symbol = parts[1].strip().upper()
                        self.defined_symbols.discard(symbol)
                i += 1
                continue
            
            if stripped.startswith('.ifdef '):
                parts = line.strip().split()
                symbol = parts[1].strip().upper()
                
                # Only check condition if parent is active
                parent_active = cond_stack[-1][0]
                is_defined = symbol in self.defined_symbols
                is_active = parent_active and is_defined
                cond_stack.append((is_active, is_active, i + 1))
                i += 1
                continue

            if stripped.startswith('.ifndef '):
                parts = line.strip().split()
                symbol = parts[1].strip().upper()

                # Only check condition if parent is active
                parent_active = cond_stack[-1][0]
                is_defined = symbol in self.defined_symbols
                is_active = parent_active and not is_defined
                cond_stack.append((is_active, is_active, i + 1))
                i += 1
                continue
            
            if stripped in ('.ifdef', '.ifndef'):
                raise PreprocessorError(f"Missing symbol in {stripped}", i + 1)

            if stripped.startswith('.if'):
                cond_stack.append((cond_stack[-1][0], None, i + 1))

            elif stripped in ('.else', '.endif') and cond_stack[-1][1] is None:
                if stripped == '.endif':
                    cond_stack.pop()

            elif stripped == '.else':
                if len(cond_stack) <= 1:
                    raise PreprocessorError("Unexpected .else without .ifdef/.ifndef", i + 1)
                
                current_active, has_matched, start_line = cond_stack.pop()
                parent_active = cond_stack[-1][0] if cond_stack else True

                # .else activates only if parent is active and no branch has matched yet
                new_active = parent_active and not has_matched
                cond_stack.append((new_active, has_matched or new_active, start_line))
                i += 1
                continue
            
            elif stripped == '.endif':
                if len(cond_stack) <= 1:
                    raise PreprocessorError("Unexpected .endif without .ifdef/.ifndef", i + 1)
                cond_stack.pop()
                i += 1
                continue
            
            # Regular line - include if active
            if cond_stack[-1][0]:
                output_lines.append(line)
                kept_line_numbers.append(i+1)
            
            i += 1
        
        # Check for unclosed conditionals
        if len(cond_stack) > 1:
            open_line = cond_stack[-1][2]
            raise PreprocessorError("Unclosed .ifdef/.ifndef (missing .endif)", line=open_line, col=1)
        
        # Store last kept line mapping so callers can relate processed lines back to
        # the original file line numbers.
        self.last_kept_line_numbers = kept_line_numbers
        return '\n'.join(output_lines), self.defined_symbols

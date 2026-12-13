
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Recursive-descent parser for the ZAP language.

Converts a token stream into a frozen-dataclass AST.  Tracks source
locations (line/col) for every statement and declaration so that later
phases can map errors back to the original source.
"""

from typing import NoReturn, Callable, cast
from tokenizer import Tokenizer, Token
from token_types import *
from ast_nodes import *
from errors import SyntaxError, print_error
from write_analysis import find_exits, find_rti

class Parser:
    """Parse ZAP source text into an AST program."""
    def __init__(self, source: str, filename: str | None = None, initial_struct_names: set[str] | None = None) -> None:
        """Initialize parser state and tokenize the input source."""
        self.filename: str = filename or "<input.act>"
        # Remove BOM if present (can be \ufeff or UTF-8 BOM misinterpreted as 'ï»¿')
        if source.startswith('\ufeff'):
            source = source[1:]
        elif source.startswith('ï»¿'):
            # UTF-8 BOM misinterpreted by non-UTF-8-aware decoder
            source = source[3:]
        self.source: str = source
        self.source_lines: list[str] = source.splitlines()
        self.tok = Tokenizer(source)
        self.tok.tokenize()
        self.tokens: list[Token] = self.tok._getTokens()        
        # Current token - always maintain a Token (use EOF token when empty)
        self.cur: Token = self.tokens[0] if self.tokens else Token(TOK_EOF, "", 1, 1)
        self.pos = 0
        # Debug maps
        self.current_proc_name: str | None = None
        self.handler_blocks: list[Token] | None = None  # ASM blocks of the procedure with #INTERRUPT that is being parsed
        # Statement source: id(node) -> (filename, line, col, line_text)
        self.stmt_src: dict[int, tuple[str, int, int, str]] = {}
        # Declaration source: (filename, line, col, line_text)
        self.local_decl_src: dict[tuple[str, str], tuple[str, int, int, str]] = {}
        self.global_decl_src: dict[str, tuple[str, int, int, str]] = {}
        # Proc/Func source: name -> (filename, line, col, line_text)
        self.proc_src: dict[str, tuple[str, int, int, str]] = {}
        self.param_src: dict[tuple[str, str], tuple[str, int, str]] = {}
        # Struct names for type checking in parse_declaration
        self.struct_names: set[str] = set((s.upper() for s in (initial_struct_names or set())))

    def _readable_token(self, ttype: str, tvalue: str | None = None) -> str:
        """Return a human-readable description for a token type/value.

        The mapping contains either a string or a callable that accepts an optional
        token value and returns a string. Type annotations are explicit to avoid
        Pylance errors where the inferred type could be "object".
        """
        mapping: dict[str, str | Callable[[str | None], str]] = {
            TOK_IDENT: "identifier",
            TOK_NUMBER: "number",
            TOK_STRING: "string",
            TOK_KEYWORD: (lambda v: f"keyword '{v}'" if v else "keyword"),
            TOK_TYPE: (lambda v: f"type '{v}'" if v else "type"),
            TOK_TYPEMOD: "type modifier",
            TOK_PTR: "pointer '^'",
            TOK_DELIM: "delimiter",
            TOK_EQU: "'='",
            TOK_OP: (lambda v: f"'{v}'" if v else "operator"),
            TOK_AT: "'@'",
            TOK_EOF: "end of file",
            TOK_SQB: "square brackets '[]'",
            TOK_PREPROC: "preprocessor directive",
            TOK_ASM_BLOCK: "assembly block",
            TOK_DECLMOD: "declaration modifier",
            TOK_LBRACE: "'('",
            TOK_RBRACE: "')'",
            TOK_LCURLY: "'{'",
            TOK_RCURLY: "'}'",
        }
        val: str | Callable[[str | None], str] | None = mapping.get(ttype)
        if val is None:
            return ttype
        if isinstance(val, str):
            return val
        # At this point val must be a callable; cast it for the type checker
        return cast(Callable[[str | None], str], val)(tvalue)

    def advance(self) -> None:
        """Advance to the next token in the stream."""
        self.pos += 1
        if self.pos < len(self.tokens):
            self.cur: Token = self.tokens[self.pos]
        else:
            self.cur = Token(TOK_EOF, "", self.cur.line, self.cur.col)

    # True when the '^' at the current position is the binary XOR operator, not a dereference.
    def _caret_is_xor(self) -> bool:
        """XOR is followed by an operand (name, number, '(', '~', '@') on the same line;
        after ptr^ comes an operator, a delimiter or the next statement."""
        nxt: Token | None = self._peek_next()
        if nxt is None or nxt.line != self.cur.line:
            return False
        return (nxt.type in (TOK_IDENT, TOK_NUMBER, TOK_AT, TOK_LBRACE)
                or (nxt.type == TOK_OP and nxt.value in ("~", "@")))

    def _peek_next(self) -> Token | None:
        """Peek at the token after the current one without advancing"""
        next_pos: int = self.pos + 1
        if next_pos < len(self.tokens):
            return self.tokens[next_pos]
        return None

    def expect(self, kind, value=None) -> None:
        """Consume the expected token or raise a syntax error."""
        if self.cur.type != kind:
            expected = self._readable_token(kind, value)
            got = self._readable_token(self.cur.type, self.cur.value)
            raise SyntaxError(
                f'Expected {expected}, got {got}',
                line=self.cur.line,
                col=self.cur.col,
            )
        if value is not None and self.cur.value != value:
            raise SyntaxError(
                f"Expected '{value}', got '{self.cur.value}'",
                line=self.cur.line,
                col=self.cur.col,
            )
        self.advance()

    def error(self, msg) -> NoReturn:
        """Raise a syntax error at the current token position."""
        raise SyntaxError(
            msg,
            line=self.cur.line,
            col=self.cur.col
        )


    def parse_program(self) -> Program:
        """Parse the entire token stream into a Program AST."""
        decls = []
        procs = []

        # FIRST PASS: Collect struct/union/enum names so they can be used as types in declarations.
        temp_pos: int = self.pos
        temp_cur: Token = self.cur
        while self.cur.type != TOK_EOF:
            if self.cur.type == TOK_KEYWORD and self.cur.value in ("STRUCT", "UNION"):
                self.advance()  # skip "struct" / "union"
                if self.cur.type == TOK_IDENT:
                    self.struct_names.add(self.cur.value.upper())
                # Skip to end of struct/union
                while self.cur.type != TOK_EOF and not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
                    self.advance()
                if self.cur.type == TOK_KEYWORD:
                    self.advance()  # skip "end"
            elif self.cur.type == TOK_KEYWORD and self.cur.value == "ENUM":
                # Collect enum name for first-pass recognition (END-style enums)
                self.advance()  # skip "enum"
                # Optional base type (byte/word)
                if self.cur.type == TOK_TYPE:
                    self.advance()
                if self.cur.type == TOK_IDENT:
                    self.struct_names.add(self.cur.value.upper())
                # Skip to closing 'END'
                while self.cur.type != TOK_EOF and not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
                    self.advance()
                if self.cur.type == TOK_KEYWORD and self.cur.value == "END":
                    self.advance()
            else:
                self.advance()
        
        # RESET to beginning
        self.pos: int = temp_pos
        if self.pos < len(self.tokens):
            self.cur: Token = self.tokens[self.pos]

        # SECOND PASS: Parse everything
        while self.cur.type != TOK_EOF:
            if self.cur.type == TOK_PREPROC and self.cur.value.upper() == ".ERROR":
                # Parse .error directive at top level
                dir_line, dir_col = self.cur.line, self.cur.col
                self.advance()
                if self.cur.type != TOK_STRING:
                    self.error("Expected string after .error")
                msg: str = self.cur.value
                self.advance()
                procs.append(ErrorDirective(msg, dir_line, dir_col))
            elif self.cur.type == TOK_PREPROC and self.cur.value.upper() == ".WARNING":
                # Parse .warning directive at top level
                dir_line, dir_col = self.cur.line, self.cur.col
                self.advance()
                if self.cur.type != TOK_STRING:
                    self.error("Expected string after .warning")
                msg: str = self.cur.value
                self.advance()
                procs.append(WarningDirective(msg, dir_line, dir_col))
            elif self.cur.type == TOK_PREPROC and self.cur.value.upper() == ".INFO":
                # Parse .info directive at top level
                dir_line, dir_col = self.cur.line, self.cur.col
                self.advance()
                if self.cur.type != TOK_STRING:
                    self.error("Expected string after .info")
                msg: str = self.cur.value
                self.advance()
                procs.append(InfoDirective(msg, dir_line, dir_col))
            elif self.cur.type == TOK_OP and self.cur.value == ".":
                # Handle . followed by IDENT (preprocessor directive like .include)
                dot_line, dot_col = self.cur.line, self.cur.col
                self.advance()
                if self.cur.type == TOK_IDENT:
                    directive: str = self.cur.value.upper()
                    self.advance()
                    if directive == "INCLUDE":
                        if self.cur.type != TOK_STRING:
                            self.error("Expected string after .include")
                        # Skip .include directives for now
                        self.advance()
                    elif directive == "ERROR":
                        if self.cur.type != TOK_STRING:
                            self.error("Expected string after .error")
                        msg: str = self.cur.value
                        self.advance()
                        procs.append(ErrorDirective(msg, dot_line, dot_col))
                    elif directive == "WARNING":
                        if self.cur.type != TOK_STRING:
                            self.error("Expected string after .warning")
                        msg: str = self.cur.value
                        self.advance()
                        procs.append(WarningDirective(msg, dot_line, dot_col))
                    elif directive == "INFO":
                        if self.cur.type != TOK_STRING:
                            self.error("Expected string after .info")
                        msg: str = self.cur.value
                        self.advance()
                        procs.append(InfoDirective(msg, dot_line, dot_col))
                    elif directive == "MODULE":
                        # (removed by the module system; seen only when a source text is compiled)
                        if self.cur.type == TOK_STRING:
                            self.advance()
                    else:
                        self._unknown_directive(directive, dot_line, dot_col)
                elif self.cur.type == TOK_KEYWORD:
                    self._unknown_directive(self.cur.value, dot_line, dot_col)
                else:
                    self.error("Expected identifier after '.'")
            elif self.cur.type == TOK_KEYWORD and self.cur.value == "STRUCT":
                procs.append(self.parse_struct_def())
            elif self.cur.type == TOK_KEYWORD and self.cur.value == "UNION":
                procs.append(self.parse_union_def())
            elif self._at_port_struct():
                # port struct Name … / port union Name …: a hardware register block type
                self.advance()
                if self.cur.value == "STRUCT":
                    procs.append(self.parse_struct_def(port_prefix=True))
                else:
                    procs.append(self.parse_union_def(port_prefix=True))
            elif self.cur.type == TOK_KEYWORD and self.cur.value == "ENUM":
                decls.append(self.parse_enum())
            elif self.cur.type in (TOK_TYPE, TOK_TYPEMOD):
                decls.append(self.parse_declaration())
            elif self.cur.type == TOK_IDENT and self.cur.value.upper() in self.struct_names:
                # Struct type declaration at top level
                decls.append(self.parse_declaration())
            elif self.cur.type == TOK_KEYWORD and self.cur.value == "PROC":
                procs.append(self.parse_proc())
            elif self.cur.type == TOK_KEYWORD and self.cur.value == "FUNC":
                procs.append(self.parse_func())
            elif self.cur.type == TOK_IDENT:
                # If followed by another identifier, looks like an invalid type declaration
                nxt = self._peek_next()
                if nxt is not None and nxt.type in (TOK_IDENT, TOK_TYPE):
                    self.error(f"Unknown type '{self.cur.value}'")
                self.error(f"Expected declaration, PROC, FUNC, STRUCT, or UNION, got identifier '{self.cur.value}'")
            else:
                self.error("Expected declaration, PROC, FUNC, STRUCT, or UNION")
        program = Program(decls, procs)
        program.debug = {
            "stmt_src": self.stmt_src,
            "local_decl_src": self.local_decl_src,
            "global_decl_src": self.global_decl_src,
            "proc_src": self.proc_src,
            "source_lines": self.source_lines,
            "filename": self.filename,
        }
        return program


    def _parse_structlike_body(self, kind_name: str) -> tuple:
        """Parse the shared body of struct/union definitions after the name has been consumed.
        Returns (name, fields, is_port, port_rd, port_wr, noexport, export, start_line, start_col).
        `kind_name` is "struct" or "union" — used only in error messages.
        """
        start_line: int = self.cur.line
        start_col: int = self.cur.col

        type_name: str = self.cur.value
        self.expect(TOK_IDENT)

        is_port: bool = False
        port_rd: bool | None = None
        port_wr: bool | None = None
        noexport: bool = False
        export: bool = False
        while self.cur.type == TOK_DECLMOD:
            val: str = self.cur.value.upper()
            if val == 'PORT':
                is_port = True
                self.warn(f"#PORT is deprecated: write 'port {kind_name} {type_name}'", self.cur.line, self.cur.col)
            elif val == 'RD':
                port_rd = True
            elif val == 'WR':
                port_wr = True
            elif val == 'NOEXPORT':
                noexport = True
            elif val == 'EXPORT':
                export = True
            else:
                self.error(f"Unsupported {kind_name} modifier '{val}'")
            self.advance()

        fields = []
        seen_names: set[str] = set()

        while not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
            is_pointer = False
            # optional "port" prefix of a field (a port register inside a plain struct)
            field_port_prefix: bool = False
            if self.cur.type == TOK_TYPEMOD and self.cur.value.upper() == "PORT":
                field_port_prefix = True
                self.advance()
            if self.cur.type == TOK_PTR or (self.cur.type == TOK_OP and self.cur.value == "^"):
                is_pointer = True
                self.advance()

            if self.cur.type == TOK_TYPE:
                field_type_name: str = self.cur.value
                self.advance()
            elif self.cur.type == TOK_IDENT and self.cur.value.upper() in self.struct_names:
                field_type_name = self.cur.value
                self.advance()
            else:
                self.error(
                    f"Expected type in {kind_name} field, got "
                    f"{self._readable_token(self.cur.type, self.cur.value)}"
                )

            if not is_pointer and (self.cur.type == TOK_PTR or (self.cur.type == TOK_OP and self.cur.value == "^")):
                is_pointer = True
                self.advance()

            field_type_node = TypeNode(field_type_name, is_pointer)

            field_name: str = self.cur.value
            field_name_line: int = self.cur.line
            field_name_col: int = self.cur.col
            if field_name.startswith('_'):
                self.error("Field names cannot start with underscore")
            if field_name in seen_names:
                raise SyntaxError(
                    f"Duplicate field '{field_name}' in {kind_name} '{type_name}'",
                    line=field_name_line, col=field_name_col,
                )
            self.expect(TOK_IDENT)
            seen_names.add(field_name)

            array_sizes = None
            if self.cur.type == TOK_OP and self.cur.value == "[":
                array_sizes = []
                while self.cur.type == TOK_OP and self.cur.value == "[":
                    self.advance()
                    array_sizes.append(self.parse_expr())
                    self.expect(TOK_OP, "]")

            field_addr = None
            if self.cur.type == TOK_AT:
                self.advance()
                field_addr = self.parse_expr()

            field_is_port = field_port_prefix
            field_port_rd: bool | None = None
            field_port_wr: bool | None = None
            while self.cur.type == TOK_DECLMOD:
                val = self.cur.value.upper()
                if val == 'PORT':
                    field_is_port = True
                    self.warn("#PORT is deprecated: write 'port' before the field type", self.cur.line, self.cur.col)
                elif val == 'RD':
                    field_port_rd = True
                elif val == 'WR':
                    field_port_wr = True
                else:
                    self.error(f"Unsupported field modifier '{val}'")
                self.advance()

            fields.append(StructField(
                field_type_node, field_name, field_addr, array_sizes,
                is_port=field_is_port, port_rd=field_port_rd, port_wr=field_port_wr,
                line=field_name_line, col=field_name_col, filename=self.filename,
            ))

        self.expect(TOK_KEYWORD, "END")
        return (type_name, fields, is_port, port_rd, port_wr, noexport, export, start_line, start_col)

    # True at "port struct" / "port union" (a port struct type definition).
    def _at_port_struct(self) -> bool:
        """Lookahead: the PORT type modifier followed by the STRUCT or UNION keyword."""
        if not (self.cur.type == TOK_TYPEMOD and self.cur.value.upper() == "PORT"):
            return False
        nxt: Token | None = self.tokens[self.pos + 1] if self.pos + 1 < len(self.tokens) else None
        return nxt is not None and nxt.type == TOK_KEYWORD and nxt.value in ("STRUCT", "UNION")

    # Print a compile-time warning at a source position (compilation continues).
    def warn(self, msg: str, line: int, col: int) -> None:
        """Same one-line format as errors: file:line:col: warning: msg."""
        print_error(None, line, col, msg, filename=self.filename, severity='warning')

    def parse_struct_def(self, port_prefix: bool = False) -> StructDef:
        """Parse struct definition: [port] struct Name field_list end"""
        sl, sc = self.cur.line, self.cur.col  # position of 'struct' keyword
        self.expect(TOK_KEYWORD, "STRUCT")
        name, fields, is_port, port_rd, port_wr, noexport, export, _, _ = \
            self._parse_structlike_body("struct")
        is_port = is_port or port_prefix
        return StructDef(
            name, fields,
            is_union=False,
            is_port=is_port, port_rd=port_rd, port_wr=port_wr,
            noexport=noexport, export=export,
            line=sl, col=sc, filename=self.filename,
        )

    def parse_union_def(self, port_prefix: bool = False) -> StructDef:
        """Parse union definition: [port] union Name field_list end"""
        sl, sc = self.cur.line, self.cur.col  # position of 'union' keyword
        self.expect(TOK_KEYWORD, "UNION")
        name, fields, is_port, port_rd, port_wr, noexport, export, _, _ = \
            self._parse_structlike_body("union")
        is_port = is_port or port_prefix
        return StructDef(
            name, fields,
            is_union=True,
            is_port=is_port, port_rd=port_rd, port_wr=port_wr,
            noexport=noexport, export=export,
            line=sl, col=sc, filename=self.filename,
        )

    # Error for a directive that does not exist in ZAP.
    def _unknown_directive(self, name: str, line: int, col: int) -> NoReturn:
        """Assembler directives belong into an ASM block."""
        raise SyntaxError(f"Unknown directive '.{name}' (assembler directives can only be used in an ASM block)", line=line, col=col)

    def parse_enum(self) -> EnumDecl:
        """Parse enum declaration (END-style only):
           enum [type] Name
               item [= value]
               [,...]
           END
        """
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        self.expect(TOK_KEYWORD, "ENUM")
        # optional base type
        base = 'byte'
        if self.cur.type == TOK_TYPE:
            base: str = self.cur.value
            self.advance()
        name: str = self.cur.value
        self.expect(TOK_IDENT)

        enum_noexport: bool = False
        enum_export: bool = False
        while self.cur.type == TOK_DECLMOD:
            val: str = self.cur.value.upper()
            if val == 'NOEXPORT':
                enum_noexport = True
            elif val == 'EXPORT':
                enum_export = True
            else:
                self.error(f"Unsupported enum modifier '{val}'")
            self.advance()

        items = []
        # END-style enum, parse until END
        while not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
            item_line: int = self.cur.line
            item_col: int = self.cur.col
            if self.cur.type != TOK_IDENT:
                self.error("Expected enum member name or END")
            item_name: str = self.cur.value
            if item_name.startswith('_'):
                self.error("Enum member names cannot start with underscore")
            self.expect(TOK_IDENT)
            item_value = None
            if self.cur.type == TOK_EQU:
                self.advance()
                item_value = self.parse_expr()
            items.append(EnumItem(item_name, item_value, line=item_line, col=item_col, filename=self.filename))
            # optional trailing comma
            if self.cur.type == TOK_DELIM and self.cur.value == ',':
                self.advance()
                continue
        self.expect(TOK_KEYWORD, "END")
        return EnumDecl(name, base, items, noexport=enum_noexport, export=enum_export, line=start_line, col=start_col, filename=self.filename)


    # True when a declaration of local variables begins here.
    def _is_declaration_start(self) -> bool:
        """The name of a struct, union or enum begins one only when the name of a variable follows
        (`Point p`, `Point ^p`); `p = 1`, `p^ = 1` and `p.x = 1` are statements with a variable that
        has the same name as a type."""
        if self.cur.type in (TOK_TYPE, TOK_TYPEMOD, TOK_PTR) or self.cur.type == TOK_OP and self.cur.value == "^":
            return True
        if self.cur.type != TOK_IDENT or self.cur.value.upper() not in self.struct_names:
            return False
        ahead: list[Token] = self.tokens[self.pos + 1:self.pos + 3]
        if ahead and (ahead[0].type == TOK_PTR or ahead[0].type == TOK_OP and ahead[0].value == "^"):
            del ahead[0]
        return bool(ahead) and ahead[0].type == TOK_IDENT

    def parse_proc(self) -> ProcDecl:
        """Parse a procedure declaration and its body."""
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        self.expect(TOK_KEYWORD, "PROC")
        name: str = self.cur.value
        self.expect(TOK_IDENT)

        # record proc source info
        line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
        self.proc_src[name] = (self.filename, start_line, start_col, line_text)
        self.current_proc_name = name

        locals = []
        body = []
        params = []
        seen_names: set[str] = set()

        self.expect(TOK_LBRACE)
        # parse parameter list
        if self.cur.type != TOK_RBRACE:
            p: Parameter = self.parse_parameter()
            if p.name in seen_names:
                raise SyntaxError(f"Duplicate parameter '{p.name}' in procedure", line=p.line, col=p.col)
            seen_names.add(p.name)
            params.append(p)
            while self.cur.type == TOK_DELIM and self.cur.value == ',':
                self.advance()
                p: Parameter = self.parse_parameter()
                if p.name in seen_names:
                    raise SyntaxError(f"Duplicate parameter '{p.name}' in procedure", line=p.line, col=p.col)
                seen_names.add(p.name)
                params.append(p)
        self.expect(TOK_RBRACE)

        mods = self._parse_routine_modifiers()
        interrupt = 'INTERRUPT' in mods
        if interrupt:
            self._check_interrupt_header(name, params, mods['INTERRUPT'])
        keep, noexport, export, pure_asm = interrupt or 'KEEP' in mods, 'NOEXPORT' in mods, 'EXPORT' in mods, 'ASM' in mods

        # #asm proc: body was consumed by tokenizer as a raw ASM_BLOCK token
        if pure_asm:
            if self.cur.type != TOK_ASM_BLOCK:
                self.error("Expected assembly body after #asm")
            asm_body: str = self.cur.value
            self.advance()
            self.current_proc_name = None
            return ProcDecl(name, params, [], [], keep=keep, noexport=noexport, export=export, interrupt=interrupt,
                            pure_asm=True, asm_body=asm_body, line=start_line, col=start_col,
                            filename=self.filename)

        while self._is_declaration_start():
            decl: Declaration = self.parse_declaration()
            for d in decl.declarators:
                if d.name in seen_names:
                    raise SyntaxError(f"Duplicate local '{d.name}' in procedure", line=d.line, col=d.col)
                seen_names.add(d.name)
            locals.append(decl)

        self.handler_blocks = [] if interrupt else None
        while not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
            body.append(self.parse_stmt())
        self._check_handler_exits()

        # consume END keyword
        self.expect(TOK_KEYWORD, "END")

        self.current_proc_name = None
        return ProcDecl(name, params, locals, body, keep=keep, noexport=noexport, export=export, interrupt=interrupt, line=start_line, col=start_col, filename=self.filename)

    # Modifiers behind the parameters of a procedure or function: name → token.
    def _parse_routine_modifiers(self) -> dict[str, Token]:
        """#KEEP, #NOEXPORT, #EXPORT, #ASM, #INTERRUPT in any order."""
        found: dict[str, Token] = {}
        while self.cur.type == TOK_DECLMOD:
            name: str = self.cur.value.upper()
            if name not in ('KEEP', 'NOEXPORT', 'EXPORT', 'ASM', 'INTERRUPT'):
                self.error(f"Unsupported declaration modifier '{name}'")
            found[name] = self.cur
            self.advance()
        return found

    # An interrupt handler is started by the processor, not by a call.
    def _check_interrupt_header(self, name: str, params: list[Parameter], modifier: Token) -> None:
        """modifier: the token #INTERRUPT."""
        if params:
            raise SyntaxError(f"Interrupt handler '{name}' cannot have parameters", line=params[0].line, col=params[0].col)
        if name.upper() in ('MAIN', 'CONSTRUCTOR'):
            raise SyntaxError(f"'{name}' cannot be an interrupt handler", line=modifier.line, col=modifier.col)

    # RTI in an ASM block would leave the handler without restoring the registers.
    def _check_no_rti(self, block: Token) -> None:
        """block: ASM block in a procedure with #INTERRUPT, which the compiler ends itself."""
        at: int | None = find_rti(block.value)
        if at is None:
            return
        line, col = self._position_in(block, at)
        raise SyntaxError("RTI in a procedure with #INTERRUPT: the compiler restores the registers and adds RTI itself "
                          "(leave the procedure with 'return', or write it completely in assembler: #INTERRUPT #ASM)",
                          line=line, col=col)

    # Line and column of a character in an ASM block.
    @staticmethod
    def _position_in(block: Token, at: int) -> tuple[int, int]:
        """at: index into the text of the block."""
        before: str = block.value[:at]
        return (block.line + before.count("\n"), at - before.rfind("\n") if "\n" in before else block.col + at)

    # RTS and JMP in ASM blocks that leave a handler without restoring the registers.
    def _check_handler_exits(self) -> None:
        """Only a warning: what a JMP with an address does, or whose RTS it is, cannot be known
        exactly.  Called at the end of the procedure, when all its labels are known."""
        blocks, self.handler_blocks = self.handler_blocks or [], None
        for n, at, what in find_exits([block.value for block in blocks]):
            self.warn(f"{what} leaves a procedure with #INTERRUPT without restoring the registers "
                      "(use 'return', or write it completely in assembler: #INTERRUPT #ASM)", *self._position_in(blocks[n], at))

    def parse_func(self) -> FuncDecl:
        """Parse a function declaration and its body."""
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        self.expect(TOK_KEYWORD, "FUNC")
        
        # return type: can be TYPE (byte/word) or STRUCT_NAME
        ret_type_tok: Token = self.cur
        if self.cur.type == TOK_TYPE:
            self.advance()
            ret_type_base: str = ret_type_tok.value
        elif self.cur.type == TOK_IDENT and self.cur.value.upper() in self.struct_names:
            # Struct return type
            ret_type_base: str = self.cur.value
            self.advance()
        else:
            self.error(f"Expected type for function return, got {self._readable_token(self.cur.type, self.cur.value)}")
        
        ret_is_pointer = False
        if self.cur.type == TOK_PTR or (self.cur.type == TOK_OP and self.cur.value == "^"):
            ret_is_pointer = True
            self.advance()
        
        name: str = self.cur.value
        self.expect(TOK_IDENT)
        
        locals = []
        body = []
        params = []
        seen_names: set[str] = set()
        
        self.expect(TOK_LBRACE)
        # parse parameter list
        if self.cur.type != TOK_RBRACE:
            p: Parameter = self.parse_parameter()
            if p.name in seen_names:
                raise SyntaxError(f"Duplicate parameter '{p.name}' in function", line=p.line, col=p.col)
            seen_names.add(p.name)
            params.append(p)
            while self.cur.type == TOK_DELIM and self.cur.value == ',':
                self.advance()
                p: Parameter = self.parse_parameter()
                if p.name in seen_names:
                    raise SyntaxError(f"Duplicate parameter '{p.name}' in function", line=p.line, col=p.col)
                seen_names.add(p.name)
                params.append(p)
        self.expect(TOK_RBRACE)
        
        mods = self._parse_routine_modifiers()
        if 'INTERRUPT' in mods:
            token = mods['INTERRUPT']
            raise SyntaxError("#INTERRUPT is only for procedures: an interrupt handler has no result", line=token.line, col=token.col)
        keep, noexport, export, pure_asm = 'KEEP' in mods, 'NOEXPORT' in mods, 'EXPORT' in mods, 'ASM' in mods

        # #ASM func: consume raw assembly block token and return without parsing body
        if pure_asm:
            if self.cur.type != TOK_ASM_BLOCK:
                self.error("Expected assembly body after #asm")
            asm_body: str = self.cur.value
            self.advance()
            line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
            self.proc_src[name] = (self.filename, start_line, start_col, line_text)
            return FuncDecl(name, TypeNode(ret_type_base, ret_is_pointer), params, [], [],
                            keep=keep, noexport=noexport, export=export,
                            pure_asm=True, asm_body=asm_body,
                            line=start_line, col=start_col, filename=self.filename)

        while self._is_declaration_start():
            decl: Declaration = self.parse_declaration()
            for d in decl.declarators:
                if d.name in seen_names:
                    raise SyntaxError(f"Duplicate local '{d.name}' in function", line=d.line, col=d.col)
                seen_names.add(d.name)
            locals.append(decl)

        while not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
            body.append(self.parse_stmt())

        # consume END keyword
        self.expect(TOK_KEYWORD, "END")

        line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
        self.proc_src[name] = (self.filename, start_line, start_col, line_text)

        return FuncDecl(name, TypeNode(ret_type_base, ret_is_pointer), params, locals, body, keep=keep, noexport=noexport, export=export, line=start_line, col=start_col, filename=self.filename)

    def parse_parameter(self) -> Parameter:
        """Parse a single parameter with optional default value."""
        # Note: the 'type' token can be TOK_TYPE (byte/word) or a STRUCT_NAME, optionally const
        is_const = False
        if self.cur.type == TOK_TYPEMOD and self.cur.value.upper() == "CONST":
            is_const = True
            self.advance()
        
        type_tok: Token = self.cur
        if self.cur.type == TOK_TYPE:
            self.advance()
            type_base: str = type_tok.value
        elif self.cur.type == TOK_IDENT and self.cur.value.upper() in self.struct_names:
            # Struct parameter type
            type_base: str = self.cur.value
            self.advance()
        else:
            self.error(f"Expected type for parameter, got {self._readable_token(self.cur.type, self.cur.value)}")
        
        is_pointer = False
        if self.cur.type == TOK_PTR or (self.cur.type == TOK_OP and self.cur.value == "^"):
            is_pointer = True
            self.advance()
        
        name: str = self.cur.value
        name_line: int = self.cur.line
        name_col: int = self.cur.col
        self.expect(TOK_IDENT)
        
        is_array = False
        if self.cur.type == TOK_OP and self.cur.value == '[':
            self.advance()
            self.expect(TOK_OP, ']')
            is_array = True
        
        # Parse optional default value: = expression
        default_value = None
        if self.cur.type == TOK_EQU:
            self.advance()
            default_value = self.parse_expr()
        
        return Parameter(TypeNode(type_base, is_pointer), name, is_array, default_value, name_line, name_col, filename=self.filename)

    def parse_init_value(self):
        """Parse an initializer value: either a nested list { ... } or an expression."""
        if self.cur.type == TOK_LCURLY:
            # Nested list initializer — capture position of opening brace
            init_line = self.cur.line
            init_col = self.cur.col
            self.advance()
            values = []
            if self.cur.type != TOK_RCURLY:
                values.append(self.parse_init_value())
                while self.cur.type == TOK_DELIM and self.cur.value == ',':
                    self.advance()
                    # Allow trailing comma
                    if self.cur.type == TOK_RCURLY:
                        break
                    values.append(self.parse_init_value())
            self.expect(TOK_RCURLY)
            return ListInit(values, line=init_line, col=init_col)
        else:
            # Regular expression
            return self.parse_expr()

    def parse_declaration(self) -> Declaration:
        """Parse a variable declaration with modifiers and declarators."""
        is_const = False
        is_static = False
        is_volatile = False
        is_port = False
        port_rd = False
        port_wr = False

        # CONST or STATIC prefix (PORT is now a declaration modifier #PORT)
        while self.cur.type == TOK_TYPEMOD:
            if self.cur.value.upper() == "CONST":
                is_const = True
            elif self.cur.value.upper() == "STATIC":
                is_static = True
            elif self.cur.value.upper() == "VOLATILE":
                is_volatile = True
            elif self.cur.value.upper() == "PORT":
                is_port = True
            else:
                self.error("Unsupported type modifier")
            self.advance()

        # C-style per-declarator pointers: ^ goes with each declarator name, not the type.
        # Legacy prefix form (^type name) is accepted but applies only to the first declarator.
        _prefix_caret_pending: bool = False
        if self.cur.type == TOK_PTR or (self.cur.type == TOK_OP and self.cur.value == "^"):
            _prefix_caret_pending = True
            self.advance()

        # type (built-in or struct name)
        type_tok: Token = self.cur
        if self.cur.type == TOK_TYPE:
            # Built-in type (byte, word)
            self.expect(TOK_TYPE)
        elif self.cur.type == TOK_IDENT and self.cur.value.upper() in self.struct_names:
            # Struct type
            self.advance()
        else:
            self.expect(TOK_TYPE)

        def _is_sqb(val=None):
            """Check for a square bracket token, optionally matching a value."""
            # Accept either dedicated square-bracket tokens or OP tokens carrying '[' or ']'
            if self.cur.type == TOK_SQB:
                return val is None or self.cur.value == val
            if self.cur.type == TOK_OP and self.cur.value in ("[", "]"):
                return val is None or self.cur.value == val
            return False

        def _expect_sqb(val) -> None:
            """Consume an expected square bracket token."""
            if not _is_sqb(val):
                self.error(f"Expected '{val}'")
            self.advance()

        def parse_declarator() -> Declarator:
            """Parse a single declarator including arrays, init, and address."""
            nonlocal _prefix_caret_pending
            # Per-declarator ^ (C-style): "byte ^ptr1, ^ptr2" makes each independently a pointer.
            # Legacy prefix form "^byte ptr1" sets _prefix_caret_pending for the first declarator only.
            _decl_is_ptr: bool = _prefix_caret_pending
            _prefix_caret_pending = False  # consumed; subsequent declarators must use their own ^
            if self.cur.type == TOK_PTR or (self.cur.type == TOK_OP and self.cur.value == "^"):
                _decl_is_ptr = True
                self.advance()

            # ident
            name: str = self.cur.value
            if name.startswith('_'):
                self.error("Variable names cannot start with underscore")
            decl_line: int = self.cur.line
            decl_col: int = self.cur.col
            self.expect(TOK_IDENT)

            # Parse array dimensions (may have multiple [size] clauses)
            array_sizes = []
            while _is_sqb("["):
                # [expr] or []
                self.advance()
                if not _is_sqb("]"):
                    array_sizes.append(self.parse_expr())
                else:
                    # [] → infer size from initializer
                    array_sizes.append(IntLiteral(-1))
                _expect_sqb("]")  # closing ]

            # For backward compatibility, keep array_size for single dimension
            array_size = array_sizes[0] if len(array_sizes) == 1 else None

            init = None
            address = None

            # init / address (any order, at most once each)
            while True:
                if self.cur.type == TOK_EQU and init is None:
                    self.advance()

                    # list initializer { ... }
                    if self.cur.type == TOK_LCURLY:
                        # Capture position of opening brace
                        init_line = self.cur.line
                        init_col = self.cur.col
                        self.advance()
                        values = []
                        if self.cur.type != TOK_RCURLY:
                            values.append(self.parse_init_value())
                            while self.cur.type == TOK_DELIM and self.cur.value == ',':
                                self.advance()
                                # Allow trailing comma
                                if self.cur.type == TOK_RCURLY:
                                    break
                                values.append(self.parse_init_value())
                        self.expect(TOK_RCURLY)
                        init = ListInit(values, line=init_line, col=init_col)
                        continue

                    # string initializer
                    if self.cur.type == TOK_STRING:
                        val: str = self.cur.value
                        str_line: int = self.cur.line
                        str_col: int = self.cur.col
                        self.advance()
                        init = StringInit(val, line=str_line, col=str_col)
                        continue

                    init = ExprInit(self.parse_expr())
                    continue

                if self.cur.type == TOK_AT and address is None:
                    self.advance()
                    address = self.parse_expr()
                    continue
                break

            # record declaration source
            line_text: str = self.source_lines[decl_line-1] if 1 <= decl_line <= len(self.source_lines) else ""
            if self.current_proc_name:
                self.local_decl_src[(self.current_proc_name, name)] = (self.filename, decl_line, decl_col, line_text)
            else:
                self.global_decl_src[name] = (self.filename, decl_line, decl_col, line_text)

            # Create Declarator with multi-dimensional support
            return Declarator(
                name=name,
                is_pointer=_decl_is_ptr,
                array_size=array_size,
                address=address,
                initializer=init,
                array_sizes=array_sizes if array_sizes else None,
                line=decl_line,
                col=decl_col,
                is_static=is_static,
                filename=self.filename,
            )

        declarators: list[Declarator] = [parse_declarator()]

        while self.cur.type == TOK_DELIM and self.cur.value == ',':
            self.advance()
            declarators.append(parse_declarator())

        # Optional trailing declaration modifiers: #KEEP, #NOEXPORT, #EXPORT, #ZP, #BSS
        keep = False
        noexport = False
        export = False
        force_zp = False
        force_bss = False
        while self.cur.type == TOK_DECLMOD:
            val: str = self.cur.value.upper()
            if val == 'KEEP':
                keep = True
            elif val == 'NOEXPORT':
                noexport = True
            elif val == 'EXPORT':
                export = True
            elif val == 'PORT':
                is_port = True
                self.warn("#PORT is deprecated: write 'port' before the type (port byte NAME @address)",
                          self.cur.line, self.cur.col)
            elif val == 'RD':
                port_rd = True
            elif val == 'WR':
                port_wr = True
            elif val == 'ZP':
                force_zp = True
            elif val == 'BSS':
                force_bss = True
            else:
                self.error(f"Unsupported declaration modifier '{val}'")
            self.advance()

        return Declaration(
            is_const=is_const,
            type=TypeNode(type_tok.value, False),
            declarators=declarators,
            is_static=is_static,
            is_volatile=is_volatile,
            is_port=is_port,
            port_rd=port_rd,
            port_wr=port_wr,
            keep=keep,
            noexport=noexport,
            export=export,
            force_zp=force_zp,
            force_bss=force_bss,
        )


    def parse_lvalue(self) -> Identifier | SubscriptExpr | FieldAccess | DerefExpr:
        """Parse an assignable expression (identifier, subscript, field, deref).

        Supports:
          identifier, identifier[i], identifier^, identifier^.field,
          identifier.field, and (expr)^ for complex pointer dereference.
        """
        if self.cur.type == TOK_LBRACE:
            # (expr)^ syntax — parenthesized expression followed by dereference
            paren_line: int = self.cur.line
            paren_col: int = self.cur.col
            self.advance()  # consume (
            inner = self.parse_expr()
            if self.cur.type != TOK_RBRACE:
                self.error("Expected ')' after expression")
            self.advance()  # consume )
            # Option A: REQUIRE ^ immediately after (expr)
            if not ((self.cur.type == TOK_PTR) or (self.cur.type == TOK_OP and self.cur.value == "^")):
                self.error("Expected '^' after parenthesized expression in assignment target")
            deref_line: int = self.cur.line
            deref_col: int = self.cur.col
            self.advance()  # consume ^
            node = DerefExpr(inner, line=deref_line, col=deref_col, filename=self.filename)
            # Allow .field after (expr)^ for struct pointer arithmetic
            if self.cur.type == TOK_OP and self.cur.value == ".":
                self.advance()
                if self.cur.type != TOK_IDENT:
                    self.error("Expected field name after '.'")
                field_name: str = self.cur.value
                field_line: int = self.cur.line
                field_col: int = self.cur.col
                self.advance()
                node = FieldAccess(node, field_name, is_deref=True, line=field_line, col=field_col, filename=self.filename)
            return node

        if self.cur.type != TOK_IDENT:
            self.error("Expected identifier or '(' in assignment target")

        name_line: int = self.cur.line
        name_col: int = self.cur.col
        node = Identifier(self.cur.value, line=name_line, col=name_col, filename=self.filename)
        self.advance()

        while True:
            if self.cur.type in (TOK_SQB, TOK_OP) and self.cur.value == "[":
                br_line: int = self.cur.line
                br_col: int = self.cur.col
                self.advance()
                idx = self.parse_expr()
                if self.cur.type in (TOK_SQB, TOK_OP) and self.cur.value == "]":
                    self.advance()
                else:
                    self.error("Expected ']' after subscript")
                node = SubscriptExpr(node, idx, line=br_line, col=br_col, filename=self.filename)
                continue
            if (self.cur.type == TOK_PTR) or (self.cur.type == TOK_OP and self.cur.value == "^"):
                # Check for ptr^.field pattern BEFORE treating ^ as postfix deref
                # This MUST be checked first because ^ can also be binary XOR operator
                next_tok: Token | None = self._peek_next()
                if next_tok and next_tok.type == TOK_OP and next_tok.value == ".":
                    # This is ptr^.field - consume ^ and '.', then field name
                    ptr_line: int = self.cur.line
                    ptr_col: int = self.cur.col
                    self.advance()  # consume ^
                    dot_line: int = self.cur.line
                    dot_col: int = self.cur.col
                    self.advance()  # consume .
                    if self.cur.type != TOK_IDENT:
                        self.error("Expected field name after '.'")
                    field_line: int = self.cur.line
                    field_col: int = self.cur.col
                    field_name: str = self.cur.value
                    self.advance()
                    node = FieldAccess(DerefExpr(node, line=ptr_line, col=ptr_col, filename=self.filename), field_name, is_deref=True, line=field_line, col=field_col, filename=self.filename)
                    continue
                # Also check if this might be binary XOR (a ^ b) rather than postfix deref
                # If next token could start an expression operand on the same line, it's probably XOR
                if next_tok and (next_tok.type in (TOK_IDENT, TOK_NUMBER, TOK_AT) or
                                (next_tok.type == TOK_OP and next_tok.value in ("~", "@", "("))) and \
                   next_tok.line == self.cur.line:
                    # This looks like binary XOR (a ^ b), don't consume the ^
                    break
                # Otherwise, treat as postfix dereference
                deref_line: int = self.cur.line
                deref_col: int = self.cur.col
                self.advance()
                node = DerefExpr(node, line=deref_line, col=deref_col, filename=self.filename)
                continue
            # Handle field access: obj.field
            if self.cur.type == TOK_OP and self.cur.value == ".":
                dot_line: int = self.cur.line
                dot_col: int = self.cur.col
                self.advance()
                if self.cur.type != TOK_IDENT:
                    self.error("Expected field name after '.'")
                field_line: int = self.cur.line
                field_col: int = self.cur.col
                field_name: str = self.cur.value
                self.advance()
                node = FieldAccess(node, field_name, is_deref=False, line=field_line, col=field_col, filename=self.filename)
                continue
            # Handle pointer field access: ptr^.field (handled as ptr^ then field)
            break

        return node

    def parse_assign(self) -> CallStmt | AssignStmt:
        """Parse an assignment or call statement starting with an lvalue."""
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        lhs: Identifier | SubscriptExpr | FieldAccess | DerefExpr = self.parse_lvalue()

        # defensive: if after lvalue we see '(', treat as a call statement
        if self.cur.type == TOK_LBRACE:
            if not isinstance(lhs, Identifier):
                self.error("Call target must be identifier")
            # parse args
            self.advance()
            args = []
            if self.cur.type != TOK_RBRACE:
                # Allow empty first argument (skipped)
                if self.cur.type == TOK_DELIM and self.cur.value == ',':
                    args.append(None)
                else:
                    args.append(self.parse_expr())
                while self.cur.type == TOK_DELIM and self.cur.value == ',':
                    self.advance()
                    # Check for empty argument (skipped parameter)
                    if self.cur.type == TOK_RBRACE or (self.cur.type == TOK_DELIM and self.cur.value == ','):
                        args.append(None)
                    else:
                        args.append(self.parse_expr())
            self.expect(TOK_RBRACE)
            return CallStmt(lhs.name, args, line=start_line, col=start_col, filename=self.filename)

        if self.cur.type == TOK_COMPOUNDASSIGN:
            op_str: str = self.cur.value   # "+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>"
            self.advance()
            rhs_expr = self.parse_expr()
            # Desugar: lhs op= rhs_expr  →  lhs = lhs op rhs_expr
            binary = BinaryExpr(lhs, BinOp(op_str), rhs_expr, line=start_line, col=start_col, filename=self.filename)
            node = AssignStmt(lhs, binary, line=start_line, col=start_col, filename=self.filename)
            line_text: str = (self.source_lines[start_line-1]
                              if 1 <= start_line <= len(self.source_lines) else "")
            self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
            return node

        self.expect(TOK_EQU)

        rhs = self.parse_expr()
        node = AssignStmt(lhs, rhs, line=start_line, col=start_col, filename=self.filename)
        line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
        self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
        return node

    def parse_term(self):
        """Parse multiplicative expressions (*, /, %)."""
        node = self.parse_factor()
        while self.cur.type == TOK_OP and self.cur.value in ("*", "/", "%"):
            op = BinOp(self.cur.value)
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_factor()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node


    def parse_shift(self):
        """Parse shift expressions (<<, >>)."""
        node = self.parse_add()
        while self.cur.type == TOK_OP and self.cur.value in ("<<", ">>"):
            op = BinOp(self.cur.value)
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_add()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node


    def parse_add(self):
        """Parse additive expressions (+, -)."""
        node = self.parse_term()
        while self.cur.type == TOK_OP and self.cur.value in ("+", "-"):
            op = BinOp(self.cur.value)
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_term()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node


    def parse_rel(self):
        """Parse relational expressions (==, !=, <, <=, >, >=)."""
        node = self.parse_shift()
        while self.cur.type == TOK_OP and self.cur.value in (
            "==", "!=", "<", "<=", ">", ">="
        ):
            op = BinOp(self.cur.value)
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_shift()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node


    def parse_bitwise_and(self):
        """Parse bitwise AND expressions."""
        node = self.parse_rel()
        while self.cur.type == TOK_OP and self.cur.value == "&":
            op: BinOp = BinOp.BAND
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_rel()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node


    def parse_bitwise_xor(self):
        """Parse bitwise XOR expressions."""
        node = self.parse_bitwise_and()
        while self.cur.type == TOK_OP and self.cur.value == "^":
            op: BinOp = BinOp.BXOR
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_bitwise_and()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node


    def parse_bitwise_or(self):
        """Parse bitwise OR expressions."""
        node = self.parse_bitwise_xor()
        while self.cur.type == TOK_OP and self.cur.value == "|":
            op: BinOp = BinOp.BOR
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_bitwise_xor()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node


    def parse_logic_and(self):
        """Parse logical AND expressions."""
        node = self.parse_bitwise_or()
        while self.cur.type == TOK_OP and self.cur.value == "&&":
            op: BinOp = BinOp.LAND
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_bitwise_or()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node


    def parse_logic_or(self):
        """Parse logical OR expressions."""
        node = self.parse_logic_and()
        while self.cur.type == TOK_OP and self.cur.value == "||":
            op: BinOp = BinOp.LOR
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            rhs = self.parse_logic_and()
            node = BinaryExpr(node, op, rhs, line=op_line, col=op_col, filename=self.filename)
        return node

    def parse_expr(self):
        """Parse a full expression using precedence climbing."""
        return self.parse_logic_or()

    def parse_factor(self):
        """Parse a primary expression and unary operators."""
        # Handle unary operators (prefix)
        if self.cur.type == TOK_AT:
            # Address-of operator @expr
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            operand = self.parse_factor()  # Parse the expression to take address of
            return UnaryExpr(UnOp.ADDROF, operand, line=op_line, col=op_col, filename=self.filename)
        
        if self.cur.type == TOK_OP and self.cur.value == "~":
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            operand = self.parse_factor()  # Recursive call for nested unary operators
            return UnaryExpr(UnOp.BNOT, operand, line=op_line, col=op_col, filename=self.filename)
        
        if self.cur.type == TOK_OP and self.cur.value == "!":
            # Logical NOT operator
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            operand = self.parse_factor()  # Recursive call for nested unary operators
            return UnaryExpr(UnOp.NOT, operand, line=op_line, col=op_col, filename=self.filename)

        if self.cur.type == TOK_OP and self.cur.value == "-":
            # Unary negation: -expr
            op_line: int = self.cur.line
            op_col: int = self.cur.col
            self.advance()
            operand = self.parse_factor()  # Recursive call for nested unary operators
            return UnaryExpr(UnOp.NEG, operand, line=op_line, col=op_col, filename=self.filename)


        if self.cur.type == TOK_NUMBER:
            val: str = self.cur.value
            num_line: int = self.cur.line
            num_col: int = self.cur.col
            self.advance()
            return IntLiteral(int(val, 0), line=num_line, col=num_col, filename=self.filename)

        if self.cur.type == TOK_STRING:
            val: str = self.cur.value
            str_line: int = self.cur.line
            str_col: int = self.cur.col
            self.advance()
            return StringLiteral(val, line=str_line, col=str_col, filename=self.filename)

        if self.cur.type == TOK_IDENT:
            name: str = self.cur.value
            name_line: int = self.cur.line
            name_col: int = self.cur.col
            node = Identifier(name, line=name_line, col=name_col, filename=self.filename)
            self.advance()

            while True:
                # function call as expression: ident(...)
                # '(' must be on the same line as the identifier to avoid
                # consuming a '(' that starts a new statement (e.g. (ptr+1)^ = val)
                if self.cur.type == TOK_LBRACE and self.cur.line == name_line:
                    # parse argument list
                    self.advance()
                    args = []
                    if self.cur.type != TOK_RBRACE:
                        # Allow empty first argument (skipped)
                        if self.cur.type == TOK_DELIM and self.cur.value == ',':
                            args.append(None)
                        else:
                            args.append(self.parse_expr())
                        while self.cur.type == TOK_DELIM and self.cur.value == ',':
                            self.advance()
                            # Check for empty argument (skipped parameter)
                            if self.cur.type == TOK_RBRACE or (self.cur.type == TOK_DELIM and self.cur.value == ','):
                                args.append(None)
                            else:
                                args.append(self.parse_expr())
                    self.expect(TOK_RBRACE)
                    node = CallExpr(name, args, line=name_line, col=name_col, filename=self.filename)
                    continue  # allow postfix .field / [idx] on call result
                if self.cur.type in (TOK_SQB, TOK_OP) and self.cur.value == "[":
                    br_line: int = self.cur.line
                    br_col: int = self.cur.col
                    self.advance()
                    idx = self.parse_expr()
                    if self.cur.type in (TOK_SQB, TOK_OP) and self.cur.value == "]":
                        self.advance()
                    else:
                        self.error("Expected ']' after subscript")
                    node = SubscriptExpr(node, idx, line=br_line, col=br_col, filename=self.filename)
                    continue
                # IMPORTANT: Check for ptr^.field BEFORE checking for standalone ^
                # This must be checked first because ^ can be consumed as postfix deref
                if self.cur.type == TOK_PTR:
                    next_tok: Token | None = self._peek_next()
                    if next_tok and ((next_tok.type == TOK_OP and next_tok.value in (".", ":")) or (next_tok.type == TOK_DELIM and next_tok.value == ":")):
                        ptr_line: int = self.cur.line
                        ptr_col: int = self.cur.col
                        self.advance()  # consume ^
                        dot_line: int = self.cur.line
                        dot_col: int = self.cur.col
                        self.advance()  # consume '.' or ':'
                        field_line: int = self.cur.line
                        field_col: int = self.cur.col
                        field_name: str = self.cur.value
                        self.expect(TOK_IDENT)
                        node = FieldAccess(DerefExpr(node, line=ptr_line, col=ptr_col, filename=self.filename), field_name, is_deref=True, line=field_line, col=field_col, filename=self.filename)
                        continue
                # For caret: only treat as postfix dereference if next token cannot start an expression
                # If it could be an expression (IDENT, NUMBER, LBRACE, etc.), then it's likely binary XOR
                if self.cur.type == TOK_PTR:
                    deref_line: int = self.cur.line
                    deref_col: int = self.cur.col
                    self.advance()
                    node = DerefExpr(node, line=deref_line, col=deref_col, filename=self.filename)
                    continue
                # Check for caret as postfix dereference
                # Only consume it if the next token is NOT an identifier or number (which would indicate binary XOR)
                if self.cur.type == TOK_OP and self.cur.value == "^":
                    if self._caret_is_xor():
                        break       # binary XOR (a ^ b), don't consume the ^
                    # Otherwise treat as postfix dereference
                    deref2_line: int = self.cur.line
                    deref2_col: int = self.cur.col
                    self.advance()
                    node = DerefExpr(node, line=deref2_line, col=deref2_col, filename=self.filename)
                    continue
                # Field access: obj.field
                if self.cur.type == TOK_OP and self.cur.value == ".":
                    dotline: int = self.cur.line
                    dotcol: int = self.cur.col
                    self.advance()
                    field_line: int = self.cur.line
                    field_col: int = self.cur.col
                    field_name: str = self.cur.value
                    self.expect(TOK_IDENT)
                    node = FieldAccess(node, field_name, is_deref=False, line=field_line, col=field_col, filename=self.filename)
                    continue
                break
            return node

        if self.cur.type == TOK_LCURLY:
            lit_line: int = self.cur.line
            lit_col: int = self.cur.col
            self.advance()
            values = []
            if self.cur.type != TOK_RCURLY:
                values.append(self.parse_init_value())
                while self.cur.type == TOK_DELIM and self.cur.value == ',':
                    self.advance()
                    if self.cur.type == TOK_RCURLY:
                        break
                    values.append(self.parse_init_value())
            self.expect(TOK_RCURLY)
            return StructLiteral(values, line=lit_line, col=lit_col, filename=self.filename)

        if self.cur.type == TOK_LBRACE:
            self.advance()
            node = self.parse_expr()
            self.expect(TOK_RBRACE)
            # Check for postfix ^ (dereference) after parenthesized expression
            # Distinguishes (ptr+1)^ (deref) from (a) ^ b (XOR):
            #   - deref: ^ is followed by non-value token (., =, ==, !=, etc.) or EOL
            #   - XOR:   ^ is followed by a value token (ident, number, @, etc.) on same line
            if (self.cur.type == TOK_PTR) or (self.cur.type == TOK_OP and self.cur.value == "^"):
                if not self._caret_is_xor():
                    deref_line: int = self.cur.line
                    deref_col: int = self.cur.col
                    self.advance()  # consume ^
                    node = DerefExpr(node, line=deref_line, col=deref_col, filename=self.filename)
                    # Allow .field after (expr)^
                    if self.cur.type == TOK_OP and self.cur.value == ".":
                        self.advance()
                        if self.cur.type != TOK_IDENT:
                            self.error("Expected field name after '.'")
                        field_name: str = self.cur.value
                        field_line: int = self.cur.line
                        field_col: int = self.cur.col
                        self.advance()
                        node = FieldAccess(node, field_name, is_deref=True, line=field_line, col=field_col)
            return node

        self.error(f"Expected expression, got {self._readable_token(self.cur.type, self.cur.value)}")

            
    def parse_if(self) -> IfStmt:
        """Parse an IF/ELSEIF/ELSE statement chain."""
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        self.expect(TOK_KEYWORD, "IF")
        cond = self.parse_expr()
        then_body = []

        while not (
            self.cur.type == TOK_KEYWORD and
            self.cur.value in ("ELSE", "ELSEIF", "END")
        ):
            then_body.append(self.parse_stmt())

        root_if = IfStmt(cond, then_body, None, line=start_line, col=start_col, filename=self.filename)
        cur_if: IfStmt = root_if

        # ELSEIF*
        while self.cur.type == TOK_KEYWORD and self.cur.value == "ELSEIF":
            self.advance()
            cond = self.parse_expr()

            body = []
            while not (
                self.cur.type == TOK_KEYWORD and
                self.cur.value in ("ELSE", "ELSEIF", "END")
            ):
                body.append(self.parse_stmt())

            next_if = IfStmt(cond, body, None, line=self.cur.line, col=self.cur.col, filename=self.filename)
            cur_if.else_body = [next_if]
            cur_if: IfStmt = next_if

        # ELSE
        if self.cur.type == TOK_KEYWORD and self.cur.value == "ELSE":
            self.advance()
            else_body = []
            while not (
                self.cur.type == TOK_KEYWORD and
                self.cur.value in ("END")
            ):
                else_body.append(self.parse_stmt())
            cur_if.else_body = else_body

        if self.cur.type == TOK_KEYWORD and self.cur.value in ("END"):
            self.advance()
        else:
            self.expect(TOK_KEYWORD, "END")
        node: IfStmt = root_if
        line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
        self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
        return node

    def parse_switch(self) -> SwitchStmt:
        """Parse a SWITCH statement with CASE/DEFAULT blocks."""
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        self.expect(TOK_KEYWORD, "SWITCH")
        expr = self.parse_expr()

        cases: list[SwitchCase] = []
        current_labels: list[Expr] = []
        current_body: list = []
        current_is_default: bool = False
        seen_label: bool = False

        def flush_case() -> None:
            """Finalize the current case and reset accumulators."""
            nonlocal current_labels, current_body, current_is_default
            if current_labels or current_body or current_is_default:
                cases.append(SwitchCase(current_labels, current_body, current_is_default))
            current_labels = []
            current_body = []
            current_is_default = False

        while not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
            if self.cur.type == TOK_KEYWORD and self.cur.value == "CASE":
                # Start a new case label; flush only if we already started a body
                if current_body:
                    flush_case()
                self.advance()
                current_labels.append(self.parse_expr())
                seen_label = True
                continue

            if self.cur.type == TOK_KEYWORD and self.cur.value == "DEFAULT":
                if current_body:
                    flush_case()
                self.advance()
                current_is_default = True
                seen_label = True
                continue

            if not seen_label:
                self.error("SWITCH requires CASE or DEFAULT before statements")

            current_body.append(self.parse_stmt())

        flush_case()

        if not cases:
            self.error("SWITCH requires at least one CASE or DEFAULT")

        self.expect(TOK_KEYWORD, "END")
        node = SwitchStmt(expr, cases, line=start_line, col=start_col, filename=self.filename)
        line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
        self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
        return node


    def parse_while(self) -> WhileStmt:
        """Parse a WHILE loop statement."""
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        self.expect(TOK_KEYWORD, "WHILE")
        cond = self.parse_expr()

        body = []
        while not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
            body.append(self.parse_stmt())

        self.expect(TOK_KEYWORD, "END")
        node = WhileStmt(cond, body, line=start_line, col=start_col, filename=self.filename)
        line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
        self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
        return node

    def parse_for(self) -> ForStmt:
        """Parse a FOR loop statement."""
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        self.expect(TOK_KEYWORD, "FOR")

        # i
        var = Identifier(self.cur.value, line=self.cur.line, col=self.cur.col, filename=self.filename)
        self.expect(TOK_IDENT)

        self.expect(TOK_EQU)
        start = self.parse_expr()

        self.expect(TOK_KEYWORD, "TO")
        end = self.parse_expr()

        step = None
        if self.cur.type == TOK_KEYWORD and self.cur.value == "STEP":
            self.advance()
            step = self.parse_expr()

        body = []
        while not (self.cur.type == TOK_KEYWORD and self.cur.value == "END"):
            body.append(self.parse_stmt())

        self.expect(TOK_KEYWORD, "END")
        node = ForStmt(var, start, end, step, body, line=start_line, col=start_col, filename=self.filename)
        line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
        self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
        return node


    def parse_repeat_until(self) -> RepeatUntilStmt:
        """Parse a REPEAT ... UNTIL loop statement."""
        start_line: int = self.cur.line
        start_col: int = self.cur.col
        self.expect(TOK_KEYWORD, "REPEAT")

        body = []
        while not (self.cur.type == TOK_KEYWORD and self.cur.value == "UNTIL"):
            if self.cur.type == TOK_EOF:
                self.error("Expected UNTIL to close REPEAT block")
            body.append(self.parse_stmt())

        self.expect(TOK_KEYWORD, "UNTIL")
        cond = self.parse_expr()

        node = RepeatUntilStmt(body, cond, line=start_line, col=start_col, filename=self.filename)
        line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
        self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
        return node


    def parse_stmt(self) -> IncbinDirective | AsmBlock | ErrorDirective | WarningDirective | InfoDirective | IfStmt | WhileStmt | RepeatUntilStmt | ForStmt | SwitchStmt | BreakStmt | ContinueStmt | ReturnStmt | CallStmt | AssignStmt:
        """Parse a single statement or directive inside a procedure/function."""
        if self.cur.type in (TOK_TYPE, TOK_TYPEMOD):
            self.error("Local variable declarations must be placed before the first statement in a procedure")

        # block terminators must NOT be parsed as statements
        if self.cur.type == TOK_KEYWORD and self.cur.value in ("END", "ENDIF", "ELSE", "UNTIL"):
            self.error(f"Unexpected block terminator {self.cur.value}")

        if self.cur.type == TOK_PREPROC and self.cur.value.upper() == ".ERROR":
            # Parse .error directive in statement context
            dir_line, dir_col = self.cur.line, self.cur.col
            self.advance()
            if self.cur.type != TOK_STRING:
                self.error("Expected string after .error")
            msg: str = self.cur.value
            self.advance()
            return ErrorDirective(msg, dir_line, dir_col)

        if self.cur.type == TOK_PREPROC and self.cur.value.upper() == ".WARNING":
            # Parse .warning directive in statement context
            dir_line, dir_col = self.cur.line, self.cur.col
            self.advance()
            if self.cur.type != TOK_STRING:
                self.error("Expected string after .warning")
            msg: str = self.cur.value
            self.advance()
            return WarningDirective(msg, dir_line, dir_col)

        if self.cur.type == TOK_PREPROC and self.cur.value.upper() == ".INFO":
            # Parse .info directive in statement context
            dir_line, dir_col = self.cur.line, self.cur.col
            self.advance()
            if self.cur.type != TOK_STRING:
                self.error("Expected string after .info")
            msg: str = self.cur.value
            self.advance()
            return InfoDirective(msg, dir_line, dir_col)

        # Handle . followed by IDENT (preprocessor directive like .include)
        if self.cur.type == TOK_OP and self.cur.value == ".":
            dot_line, dot_col = self.cur.line, self.cur.col
            self.advance()
            if self.cur.type == TOK_IDENT:
                directive: str = self.cur.value.upper()
                self.advance()
                if directive == "INCLUDE":
                    if self.cur.type != TOK_STRING:
                        self.error("Expected string after .include")
                    # Skip .include directives for now
                    self.advance()
                elif directive == "ERROR":
                    if self.cur.type != TOK_STRING:
                        self.error("Expected string after .error")
                    msg: str = self.cur.value
                    self.advance()
                    return ErrorDirective(msg, dot_line, dot_col)
                elif directive == "WARNING":
                    if self.cur.type != TOK_STRING:
                        self.error("Expected string after .warning")
                    msg: str = self.cur.value
                    self.advance()
                    return WarningDirective(msg, dot_line, dot_col)
                elif directive == "INFO":
                    if self.cur.type != TOK_STRING:
                        self.error("Expected string after .info")
                    msg: str = self.cur.value
                    self.advance()
                    return InfoDirective(msg, dot_line, dot_col)
                else:
                    self._unknown_directive(directive, dot_line, dot_col)
            elif self.cur.type == TOK_KEYWORD:
                self._unknown_directive(self.cur.value, dot_line, dot_col)
            else:
                self.error("Expected identifier after '.'")

        if self.cur.type == TOK_KEYWORD:
            if self.cur.value == "ASM":
                self.advance()
                if self.cur.type != TOK_ASM_BLOCK:
                    self.error("Expected ASM block after ASM")
                block_text: str = self.cur.value
                if self.handler_blocks is not None:
                    self._check_no_rti(self.cur)
                    self.handler_blocks.append(self.cur)
                self.advance()
                return AsmBlock(block_text)
            if self.cur.value == "IF":
                return self.parse_if()
            if self.cur.value == "WHILE":
                return self.parse_while()
            if self.cur.value == "FOR":
                return self.parse_for()
            if self.cur.value == "REPEAT":
                return self.parse_repeat_until()
            if self.cur.value == "SWITCH":
                return self.parse_switch()
            if self.cur.value == "BREAK":
                start_line: int = self.cur.line
                start_col: int = self.cur.col
                self.advance()
                node = BreakStmt(line=start_line, col=start_col, filename=self.filename)
                line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
                self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
                return node
            if self.cur.value == "CONTINUE":
                start_line: int = self.cur.line
                start_col: int = self.cur.col
                self.advance()
                node = ContinueStmt(line=start_line, col=start_col, filename=self.filename)
                line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
                self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
                return node
            if self.cur.value == "RETURN":
                start_line: int = self.cur.line
                start_col: int = self.cur.col
                self.advance()
                # Expression is optional for PROCs.
                # Only parse it if it is on the SAME LINE as 'return' — this prevents
                # the next line's statement from being mistaken for a return expression
                # when 'return' appears on a line by itself (e.g. early return in a loop).
                expr = None
                if self.cur.line == start_line and (
                    self.cur.type not in (TOK_EOF, TOK_KEYWORD) or (
                        self.cur.type == TOK_KEYWORD and self.cur.value not in ("END", "ELSE", "ELSEIF", "ENDIF")
                    )
                ):
                    # There's something after RETURN on the same line that looks like an expression
                    if self.cur.type not in (TOK_KEYWORD,):
                        expr = self.parse_expr()
                node = ReturnStmt(expr, line=start_line, col=start_col, filename=self.filename)
                line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
                self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
                return node

        # Call statement: IDENT(...)
        if self.cur.type == TOK_IDENT:
            # peek next token
            nxt: Token | None = self.tokens[self.pos+1] if self.pos+1 < len(self.tokens) else None
            if nxt is not None and nxt.type == TOK_LBRACE:
                start_line: int = self.cur.line
                start_col: int = self.cur.col
                name: str = self.cur.value
                self.advance()
                # parse arg list
                self.expect(TOK_LBRACE)
                args = []
                if self.cur.type != TOK_RBRACE:
                    # Allow empty first argument (skipped)
                    if self.cur.type == TOK_DELIM and self.cur.value == ',':
                        args.append(None)
                    else:
                        args.append(self.parse_expr())
                    while self.cur.type == TOK_DELIM and self.cur.value == ',':
                        self.advance()
                        # Check for empty argument (skipped parameter)
                        if self.cur.type == TOK_RBRACE or (self.cur.type == TOK_DELIM and self.cur.value == ','):
                            args.append(None)
                        else:
                            args.append(self.parse_expr())
                self.expect(TOK_RBRACE)
                node = CallStmt(name, args, line=start_line, col=start_col, filename=self.filename)
                line_text: str = self.source_lines[start_line-1] if 1 <= start_line <= len(self.source_lines) else ""
                self.stmt_src[id(node)] = (self.filename, start_line, start_col, line_text)
                return node

        return self.parse_assign()

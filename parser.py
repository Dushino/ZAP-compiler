
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""Recursive-descent parser for the ZAP language.

Converts a token stream into a frozen-dataclass AST.  Tracks source
locations (line/col) for every statement and declaration so that later
phases can map errors back to the original source.
"""

from typing import Any, Callable, NoReturn, TypeVar, cast
from tokenizer import Tokenizer, Token
from token_types import *
from ast_nodes import *
from errors import SyntaxError, print_error
from write_analysis import find_exits, find_rti

NodeType = TypeVar("NodeType")

# How messages name a token, for some kinds with its text.
_TOKEN_NAMES: dict[str, str] = {
    TOK_IDENT: "identifier",
    TOK_NUMBER: "number",
    TOK_STRING: "string",
    TOK_KEYWORD: "keyword '{}'",
    TOK_TYPE: "type '{}'",
    TOK_TYPEMOD: "type modifier",
    TOK_DELIM: "','",
    TOK_EQU: "'='",
    TOK_COMPOUNDASSIGN: "'{}='",
    TOK_OP: "'{}'",
    TOK_AT: "'@'",
    TOK_EOF: "end of file",
    TOK_ASM_BLOCK: "assembly block",
    TOK_DECLMOD: "declaration modifier",
    TOK_LBRACE: "'('",
    TOK_RBRACE: "')'",
    TOK_LCURLY: "'{{'",
    TOK_RCURLY: "'}}'",
}


class Parser:
    """Parse ZAP source text into an AST program."""

    _MAX_NESTING: int = 500     # parentheses and unary operators inside of each other
    operators: int              # binary operators of the outermost expression that is parsed
    _MAX_OPERATORS: int = 1000  # binary operators in one expression: each one is a level of recursion in the later passes

    # The text of a file without the directives of the preprocessor.
    def __init__(self, source: str, filename: str, struct_names: set[str]) -> None:
        """struct_names: the structs, unions and enums of the included files, in upper case."""
        self.filename: str = filename
        self.source_lines: list[str] = source.split("\n")
        self.tokens: list[Token] = Tokenizer(source).tokenize()         # the last one is TOK_EOF
        self.pos: int = 0
        self.cur: Token = self.tokens[0]
        self.nesting: int = 0                           # depth of the operand that is parsed
        self.outermost: Token | None = None             # start of the outermost expression that is parsed
        self.in_routine: bool = False
        self.handler_blocks: list[Token] | None = None  # ASM blocks of the procedure with #INTERRUPT that is being parsed
        self.struct_names: set[str] = set(struct_names)

    # ---- Tokens ----------------------------------------------------------------------------

    # What a message calls a token.
    @staticmethod
    def _readable_token(kind: str, value: str | None) -> str:
        """identifier, number, '+' …  value: None for a kind whose name has no text in it."""
        return _TOKEN_NAMES[kind].format(value)

    def advance(self) -> None:
        """Advance to the next token in the stream."""
        self.pos += 1
        self.cur = self.tokens[self.pos]

    # The token n places behind the current one.
    def _ahead(self, n: int) -> Token:
        """TOK_EOF behind the last one."""
        return self.tokens[min(self.pos + n, len(self.tokens) - 1)]

    # True when the current token has this kind and one of these texts.
    def _at(self, kind: str, *values: str) -> bool:
        """Nothing is consumed."""
        return self.cur.matches(kind, *values)

    # Consume the current token when it has this kind and text.
    def _accept(self, kind: str, value: str) -> bool:
        """True when it was there."""
        found: bool = self._at(kind, value)
        if found:
            self.advance()
        return found

    def expect(self, kind: str, value: str | None = None) -> None:
        """Consume the expected token or raise a syntax error.  value: one of several texts of this kind."""
        if self.cur.type != kind or value is not None and self.cur.value != value:
            self._error_expected(self._readable_token(kind, value))
        self.advance()

    def error(self, msg: str) -> NoReturn:
        """Raise a syntax error at the current token position."""
        raise SyntaxError(msg, line=self.cur.line, col=self.cur.col)

    # "Expected …, got …" at the current token.
    def _error_expected(self, what: str) -> NoReturn:
        """what: in the words of the message."""
        self.error(f"Expected {what}, got {self._readable_token(self.cur.type, self.cur.value)}")

    # Print a compile-time warning at a source position (compilation continues).
    def warn(self, msg: str, line: int, col: int) -> None:
        """Same one-line format as errors: file:line:col: warning: msg."""
        print_error(line, col, msg, filename=self.filename, severity='warning')

    # A node at the place of a token.
    def _node(self, make: Callable[..., NodeType], at: Token, *args: Any, **more: Any) -> NodeType:
        """make: the class of the node."""
        return make(*args, line=at.line, col=at.col, filename=self.filename, **more)

    # A name that is declared or used here.
    def _parse_name(self) -> str:
        """The current token has to be one."""
        name: str = self.cur.value
        self.expect(TOK_IDENT)
        return name

    # Modifiers behind a declaration or a name: #KEEP, #RD …
    def _parse_modifiers(self, what: str, allowed: str, port: str = "") -> dict[str, Token]:
        """Name → token.  what: for the message; port: what replaces the old #PORT ("": it was never allowed here)."""
        found: dict[str, Token] = {}
        while self.cur.type == TOK_DECLMOD:
            name: str = self.cur.value
            above: int = self._ahead(-1).line
            if above != self.cur.line:                        # MODIF-8: often meant for the declaration behind it
                self.warn(f"#{name} at the beginning of a line belongs to the declaration above it (line {above}): "
                          "a modifier stands at the end of its declaration", self.cur.line, self.cur.col)
            if name == "PORT" and port:
                self.warn(f"#PORT is deprecated: write {port}", self.cur.line, self.cur.col)
            elif name not in allowed.split():
                self.error(f"Unsupported {what} modifier '{name}'")
            found[name] = self.cur
            self.advance()
        return found

    # True when the '^' at the current position is the binary XOR operator, not a dereference.
    def _caret_is_xor(self) -> bool:
        """XOR is followed by an operand (name, number, '(', '~', '!', '@') on the same line;
        after ptr^ comes an operator, a delimiter or the next statement."""
        following: Token = self._ahead(1)
        return following.line == self.cur.line and (following.type in (TOK_IDENT, TOK_NUMBER, TOK_AT, TOK_LBRACE)
                                                    or following.matches(TOK_OP, "~", "!"))

    # True when the current token is the dot of a field.
    def _is_field_dot(self) -> bool:
        """`.error "text"` in the line below `a = f(5)` is a directive: nothing else has a string behind the name."""
        return self._at(TOK_OP, ".") and not (self._ahead(1).value in self._DIRECTIVES and self._ahead(2).type == TOK_STRING)

    _DIRECTIVES: dict[str, Callable[..., Any] | None] = {
        "ERROR": ErrorDirective, "WARNING": WarningDirective, "INFO": InfoDirective, "INCBIN": IncbinDirective, "INCLUDE": None, "MODULE": None}

    # ---- Types -----------------------------------------------------------------------------

    # True when a token is the name of a struct, union or enum.
    def _names_type(self, token: Token) -> bool:
        """One of this file or of an included one."""
        return token.type == TOK_IDENT and token.value in self.struct_names

    # `^byte p`, the old form of a pointer declaration, is an error (PTR-1).
    def _reject_caret_before_type(self) -> None:
        """At the beginning of a declaration, a field, a parameter, a result or a statement: a '^' in front of a type or a struct
        name.  Everywhere the '^' stands between the type and the name."""
        if self._at(TOK_OP, "^") and (self._ahead(1).type == TOK_TYPE or self._names_type(self._ahead(1))):
            self.error("The '^' of a pointer belongs to its name: write 'byte ^p'")

    # Name of a type: byte, word, long, or a struct, union or enum.
    def _parse_type_name(self, place: str) -> str:
        """place: what the message says about it."""
        self._reject_caret_before_type()
        name: str = self.cur.value
        if self.cur.type == TOK_IDENT and name not in self.struct_names:
            self.error(f"Unknown type '{name}'")        # (STRUCT-3)
        if self.cur.type not in (TOK_TYPE, TOK_IDENT):
            self._error_expected(f"type {place}")
        self.advance()
        return name

    # Sizes of the dimensions behind a name: [expr] …
    def _parse_dimensions(self, open_: bool) -> list[Any] | None:
        """None without any; open_: [] is possible, its size (None) comes from the initializer."""
        sizes: list[Expr | None] = []
        while self._accept(TOK_OP, "["):
            sizes.append(None if open_ and self._at(TOK_OP, "]") else self.parse_expr())
            self.expect(TOK_OP, "]")
        return sizes or None

    # ---- Program ---------------------------------------------------------------------------

    def parse_program(self) -> Program:
        """Parse the entire token stream into a Program AST."""
        # the names of the types first: they can be used in front of their definition
        for k, token in enumerate(self.tokens):
            if token.matches(TOK_KEYWORD, "STRUCT", "UNION", "ENUM"):
                name: Token = self.tokens[k + 2 if self.tokens[k + 1].type == TOK_TYPE else k + 1]          # (enum byte NAME)
                self.struct_names |= {name.value} if name.type == TOK_IDENT else set()
        decls: list = []
        procs: list = []
        while self.cur.type != TOK_EOF:
            following: Token = self._ahead(1)
            if self._at(TOK_OP, "."):
                directive = self._parse_directive()
                if directive is not None:
                    procs.append(directive)
            elif (self._at(TOK_KEYWORD, "STRUCT", "UNION")
                    or self._at(TOK_TYPEMOD, "PORT") and following.matches(TOK_KEYWORD, "STRUCT", "UNION")):
                procs.append(self.parse_struct())
            elif self._at(TOK_KEYWORD, "ENUM"):
                decls.append(self.parse_enum())
            elif self._at(TOK_KEYWORD, "PROC", "FUNC"):
                procs.append(self.parse_routine())
            elif self.cur.type in (TOK_TYPE, TOK_TYPEMOD) or self._names_type(self.cur):
                decls.append(self.parse_declaration())
            else:
                self._reject_caret_before_type()
                if self.cur.type == TOK_IDENT and following.type in (TOK_IDENT, TOK_TYPE):
                    self.error(f"Unknown type '{self.cur.value}'")
                self.error("Expected declaration, PROC, FUNC, STRUCT, or UNION"
                           + (f", got identifier '{self.cur.value}'" if self.cur.type == TOK_IDENT else ""))
        program = Program(decls, procs)
        program.debug["lines"] = {self.filename: self.source_lines}       # for the comments in the output
        return program

    # A directive that is not for the preprocessor; the current token is the dot.
    def _parse_directive(self) -> ErrorDirective | WarningDirective | InfoDirective | IncbinDirective | None:
        """None: .include and .module, which the module system has carried out."""
        start: Token = self.cur
        self.advance()
        if self.cur.type not in (TOK_IDENT, TOK_KEYWORD):
            self.error("Expected identifier after '.'")
        name: str = self.cur.value
        if name not in self._DIRECTIVES or self.in_routine and name in ("INCBIN", "INCLUDE", "MODULE"):
            raise SyntaxError(f"Unknown directive '.{name}' (assembler directives can only be used in an ASM block)",
                              line=start.line, col=start.col)
        self.advance()
        if self.cur.type != TOK_STRING:
            self.error(f"Expected string after .{name.lower()}")
        text: str = self.cur.value
        self.advance()
        make = self._DIRECTIVES[name]
        return make and (IncbinDirective(text, start.line, start.col) if make is IncbinDirective else self._node(make, start, text))

    # [port] struct NAME fields end, [port] union NAME fields end
    def parse_struct(self) -> StructDef:
        """The current token is PORT, STRUCT or UNION."""
        port: bool = self._accept(TOK_TYPEMOD, "PORT")
        start: Token = self.cur
        kind: str = start.value.lower()
        self.advance()
        at: Token = self.cur
        name: str = self._parse_name()
        mods = self._parse_modifiers(kind, "RD WR NOEXPORT EXPORT", port=f"'port {kind} {name}'")
        port = port or 'PORT' in mods
        if ('RD' in mods or 'WR' in mods) and not port:       # PORT-6
            raise SyntaxError("#RD and #WR modifiers are only valid on PORT declarations", line=at.line, col=at.col)
        found: list[StructField] = []
        while not self._at(TOK_KEYWORD, "END"):
            field: StructField = self._parse_field(kind)
            if any(f.name == field.name for f in found):
                raise SyntaxError(f"Duplicate field '{field.name}' in {kind} '{name}'", line=field.line, col=field.col)
            found.append(field)
        self.advance()
        if not found:
            raise SyntaxError(f"{kind.capitalize()} '{name}' has no fields", line=start.line, col=start.col)
        return self._node(StructDef, start, name, found, is_union=kind == "union", is_port=port, port_rd='RD' in mods,
                          port_wr='WR' in mods, noexport='NOEXPORT' in mods)

    # [port] type [^]NAME[size] … [#RD] [#WR]
    def _parse_field(self, kind: str) -> StructField:
        """A port field is a register inside of a plain struct.  kind: struct or union."""
        port: bool = self._accept(TOK_TYPEMOD, "PORT")
        base: str = self._parse_type_name(f"in {kind} field")
        t = TypeNode(base, self._accept(TOK_OP, "^"))
        at: Token = self.cur
        name: str = self._parse_name()
        sizes = self._parse_dimensions(False)
        if self.cur.type == TOK_AT:
            self.error(f"A field has no address of its own, its place is inside of the {kind}")
        mods = self._parse_modifiers("field", "RD WR", port="'port' before the field type")
        return self._node(StructField, at, t, name, sizes, is_port=port or 'PORT' in mods, port_rd='RD' in mods,
                          port_wr='WR' in mods)

    # enum [type] NAME item [= value] … end
    def parse_enum(self) -> EnumDecl:
        """A comma behind an item is optional."""
        start: Token = self.cur
        self.advance()
        base: str = self._parse_type_name("") if self.cur.type == TOK_TYPE else "BYTE"
        name: str = self._parse_name()
        mods = self._parse_modifiers("enum", "NOEXPORT EXPORT")
        items: list[EnumItem] = []
        while not self._accept(TOK_KEYWORD, "END"):
            at: Token = self.cur
            if at.type != TOK_IDENT:
                self.error("Expected enum member name or END")
            self.advance()
            items.append(self._node(EnumItem, at, at.value, self.parse_expr() if self._accept(TOK_EQU, "=") else None))
            self._accept(TOK_DELIM, ",")
        return self._node(EnumDecl, start, name, base, items, noexport='NOEXPORT' in mods)

    # ---- Variables -------------------------------------------------------------------------

    # True when a declaration of local variables begins here.
    def _is_declaration_start(self) -> bool:
        """The name of a struct, union or enum begins one only when the name of a variable follows
        (`Point p`, `Point ^p`); `p = 1`, `p^ = 1` and `p.x = 1` are statements with a variable that
        has the same name as a type."""
        name: Token = self._ahead(2 if self._ahead(1).matches(TOK_OP, "^") else 1)
        return self.cur.type in (TOK_TYPE, TOK_TYPEMOD) or self._names_type(self.cur) and name.type == TOK_IDENT

    # [const] [static] [volatile] [port] type declarator, … modifiers
    def parse_declaration(self) -> Declaration:
        """Global or local variables and constants."""
        words: set[str] = set()
        while self.cur.type == TOK_TYPEMOD:
            words.add(self.cur.value)
            self.advance()
        base: str = self._parse_type_name("of a variable")
        declarators: list[Declarator] = [self._parse_declarator()]
        while self._accept(TOK_DELIM, ","):
            declarators.append(self._parse_declarator())
        mods = self._parse_modifiers("declaration", "KEEP NOEXPORT EXPORT RD WR ZP BSS",
                                     port="'port' before the type (port byte NAME @address)")
        for name in ('NOEXPORT', 'EXPORT'):
            if self.in_routine and name in mods:
                raise SyntaxError(f"#{name} is only for global declarations", line=mods[name].line, col=mods[name].col)
        return Declaration("CONST" in words, TypeNode(base, False), declarators, is_static="STATIC" in words,
                           is_volatile="VOLATILE" in words, is_port="PORT" in words or 'PORT' in mods, port_rd='RD' in mods,
                           port_wr='WR' in mods, keep='KEEP' in mods, noexport='NOEXPORT' in mods, export='EXPORT' in mods,
                           force_zp='ZP' in mods, force_bss='BSS' in mods)

    # [^]NAME[size] … [= value] [@address], the last two in any order
    def _parse_declarator(self) -> Declarator:
        """`byte ^p, q`: only p is a pointer."""
        is_pointer: bool = self._accept(TOK_OP, "^")
        at: Token = self.cur
        name: str = self._parse_name()
        sizes = self._parse_dimensions(True)
        init: Expr | ListInit | None = None
        address: Expr | None = None
        while True:
            if init is None and self._accept(TOK_EQU, "="):
                init = self.parse_init_value()
            elif address is None and self._accept(TOK_AT, "@"):
                address = self.parse_expr()
            else:
                return self._node(Declarator, at, name, is_pointer=is_pointer, address=address, initializer=init, array_sizes=sizes)

    # List { value, ... } or { .FIELD = value }.
    def _parse_list(self) -> ListInit:
        """A comma behind the last value is allowed.  The semantic analysis checks the number of values."""
        start: Token = self.cur
        self.advance()
        field_name: str | None = None
        if self._accept(TOK_OP, "."):
            field_name = self._parse_name()
            self.expect(TOK_EQU)
        values: list[Expr | ListInit] = []
        while self.cur.type != TOK_RCURLY or field_name and not values:
            if field_name and values:
                self.error("Only one field of a union can have a value")
            values.append(self.parse_init_value())
            if not self._accept(TOK_DELIM, ","):
                break
        self.expect(TOK_RCURLY)
        return self._node(ListInit, start, values, field=field_name)

    def parse_init_value(self) -> Expr | ListInit:
        """Parse an initializer value: either a nested list { ... } or an expression."""
        return self._parse_list() if self.cur.type == TOK_LCURLY else self.parse_expr()

    # ---- Routines --------------------------------------------------------------------------

    # A procedure or function: proc NAME(params) … end, func type NAME(params) … end.
    def parse_routine(self) -> RoutineDecl:
        """The current token is PROC or FUNC."""
        start: Token = self.cur
        self.advance()
        ret_type: TypeNode | None = None
        if start.value == "FUNC":
            base: str = self._parse_type_name("for function return")
            ret_type = TypeNode(base, self._accept(TOK_OP, "^"))
        kind: str = "procedure" if ret_type is None else "function"
        name: str = self._parse_name()
        names: set[str] = set()

        def add_name(node: Parameter | Declarator, what: str) -> None:
            """Parameters and local variables share their names."""
            if node.name in names:
                raise SyntaxError(f"Duplicate {what} '{node.name}' in {kind}", line=node.line, col=node.col)
            names.add(node.name)

        self.in_routine = True
        params: list[Parameter] = []
        self.expect(TOK_LBRACE)
        while self.cur.type != TOK_RBRACE or params:
            params.append(self.parse_parameter())
            add_name(params[-1], "parameter")
            if not self._accept(TOK_DELIM, ","):
                break
        self.expect(TOK_RBRACE)

        if params and (name == "MAIN" or name == "CONSTRUCTOR" and ret_type is None):       # (a function CONSTRUCTOR is an ordinary one)
            raise SyntaxError(f"'{name}' cannot have parameters: it is called by the start code, not by the program",
                              line=params[0].line, col=params[0].col)
        mods = self._parse_modifiers("declaration", "KEEP NOEXPORT EXPORT ASM INTERRUPT COPY")
        interrupt: bool = 'INTERRUPT' in mods
        if interrupt:
            self._check_interrupt_header(name, ret_type, params, mods)
        locals_: list[Declaration] = []
        body: list = []
        asm_body: str = ""
        if 'ASM' in mods:
            asm_body = self.cur.value               # (the tokenizer reads the body behind #asm)
            self.advance()
        else:
            while self._is_declaration_start():
                locals_.append(self.parse_declaration())
                for d in locals_[-1].declarators:
                    add_name(d, "local")
            self.handler_blocks = [] if interrupt else None
            body = self._parse_block("END")
            self._check_handler_exits()
            self.advance()
        self.in_routine = False
        return self._node(RoutineDecl, start, name, ret_type, params, locals_, body, keep=interrupt or 'KEEP' in mods,
                          noexport='NOEXPORT' in mods, export='EXPORT' in mods, interrupt=interrupt, pure_asm='ASM' in mods,
                          asm_body=asm_body, copy='COPY' in mods)

    # [const] type [^]NAME[[]] [= default value]
    def parse_parameter(self) -> Parameter:
        """`byte a[]` is the address of an array, the same as `byte ^a`."""
        is_const: bool = self._accept(TOK_TYPEMOD, "CONST")
        base: str = self._parse_type_name("for parameter")
        is_pointer: bool = self._accept(TOK_OP, "^")
        at: Token = self.cur
        name: str = self._parse_name()
        if self._at(TOK_OP, "["):
            if is_pointer:
                self.error("An array of pointers cannot be a parameter (there are no pointers to pointers)")
            self.advance()
            self.expect(TOK_OP, "]")
            is_pointer = True
        default: Expr | None = self.parse_expr() if self._accept(TOK_EQU, "=") else None
        return self._node(Parameter, at, TypeNode(base, is_pointer), name, is_const, default)

    # An interrupt handler is started by the processor, not by a call.
    def _check_interrupt_header(self, name: str, ret_type: TypeNode | None, params: list[Parameter], mods: dict[str, Token]) -> None:
        """mods: the modifiers with their tokens."""
        at: Token = mods['INTERRUPT']
        if ret_type is not None:
            raise SyntaxError("#INTERRUPT is only for procedures: an interrupt handler has no result", line=at.line, col=at.col)
        if params:
            raise SyntaxError(f"Interrupt handler '{name}' cannot have parameters", line=params[0].line, col=params[0].col)
        if name in ("MAIN", "CONSTRUCTOR"):
            raise SyntaxError(f"'{name}' cannot be an interrupt handler", line=at.line, col=at.col)
        if 'COPY' in mods:
            raise SyntaxError("#COPY is not for an interrupt handler: nothing calls it", line=mods['COPY'].line, col=mods['COPY'].col)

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

    # ---- Expressions -----------------------------------------------------------------------

    # Levels of the binary operators as in C; those of one level belong together from the left (EXPR-1).
    _LEVELS: dict[str, int] = {op: level for level, ops in enumerate(
        ("||", "&&", "|", "^", "&", "== != < <= > >=", "<< >>", "+ -", "* / %")) for op in ops.split()}

    def parse_expr(self) -> Expr:
        """Parse a full expression.  The number of binary operators of an outermost one is limited: every one is a level of recursion later."""
        if self.outermost is not None:
            return self._parse_binary(0)
        self.outermost, self.operators = self.cur, 0
        expr: Expr = self._parse_binary(0)
        self.outermost = None
        return expr

    # Operands with the operators of a level and of all higher ones between them.
    def _parse_binary(self, level: int) -> Expr:
        """Precedence climbing."""
        node: Expr = self.parse_factor()
        while self.cur.type == TOK_OP and self.cur.value in self._LEVELS and self._LEVELS[self.cur.value] >= level:
            op: Token = self.cur
            self.advance()
            node = self._node(BinaryExpr, op, node, BinOp(op.value), self._parse_binary(self._LEVELS[op.value] + 1))
            self.operators += 1
            if self.operators > self._MAX_OPERATORS:
                begin: Token = cast(Token, self.outermost)
                raise SyntaxError(f"Expression has more than {self._MAX_OPERATORS} operators: store a part of it in a variable",
                                  line=begin.line, col=begin.col)
        return node

    def parse_factor(self) -> Expr:
        """One operand; the depth is limited, because it is followed by recursion."""
        outside: int = self.nesting
        self.nesting = outside + 1
        if self.nesting > self._MAX_NESTING:
            self.error("Expression is nested too deeply")
        node: Expr = self._parse_factor()
        self.nesting = outside
        return node

    _UNARY: dict[str, UnOp] = {"@": UnOp.ADDROF, "~": UnOp.BNOT, "!": UnOp.NOT, "-": UnOp.NEG}

    def _parse_factor(self) -> Expr:
        """Parse a primary expression and unary operators."""
        start: Token = self.cur
        if start.type in (TOK_AT, TOK_OP) and start.value in self._UNARY:
            self.advance()
            return self._node(UnaryExpr, start, self._UNARY[start.value], self.parse_factor())
        if start.type == TOK_NUMBER:
            if start.error:                     # (LEX-8: a letter behind the number, reported where the number is a value)
                raise SyntaxError(start.error[0], line=start.line, col=start.error[1])
            self.advance()
            return self._node(IntLiteral, start, int(start.value))
        if start.type == TOK_LCURLY:
            found: ListInit = self._parse_list()
            return self._node(StructLiteral, start, found.values, field=found.field)
        if start.type not in (TOK_IDENT, TOK_LBRACE, TOK_STRING):
            self._error_expected("expression")
        return self._parse_object(False)

    # A name, a text or an expression in parentheses with its postfixes.
    def _parse_object(self, target: bool) -> Expr:
        """target: of an assignment, where (e) alone is not possible."""
        start: Token = self.cur
        self.advance()
        if start.type == TOK_IDENT:
            return self._parse_postfixes(self._node(Identifier, start, start.value))
        if start.type == TOK_STRING:
            node: Expr = self._node(StringLiteral, start, start.value)
        else:
            node = self.parse_expr()
            self.expect(TOK_RBRACE)
        if self._at(TOK_OP, "["):               # (e)[i] is (e + i)^ (PTR-15), as in C
            at, index = self._parse_index()
            node = self._node(DerefExpr, at, self._node(BinaryExpr, at, node, BinOp.ADD, index))
        elif not self._at(TOK_OP, "^") and not self._is_field_dot():
            if target:
                self.error("Expected '^', '[' or '.' after the expression in assignment target")
            return node                         # no call: only a '(' right behind a name calls (LEX-13)
        return self._parse_postfixes(node)      # (p + 1)^, (sp)^.a[i], (sp)^.next^.x, (s).x: as behind a name

    # [index]: its place and the index.
    def _parse_index(self) -> tuple[Token, Expr]:
        """The current token is '['."""
        at: Token = self.cur
        self.advance()
        index: Expr = self.parse_expr()
        self.expect(TOK_OP, "]")
        return at, index

    # Postfixes in any order: a call behind a name, [index], ^ and .field.
    def _parse_postfixes(self, node: Any) -> Expr:
        """The '(' of a call must be on the line of the name: (ptr+1)^ = val on the next line starts a statement."""
        while True:
            at: Token = self.cur
            if at.type == TOK_LBRACE and at.line == node.line and isinstance(node, Identifier):
                node = CallExpr(node.name, self._parse_call_args(), line=node.line, col=node.col, filename=self.filename)
            elif self._at(TOK_OP, "["):
                node = self._node(SubscriptExpr, at, node, self._parse_index()[1])
            elif self._at(TOK_OP, "^") and not self._caret_is_xor():
                self.advance()
                node = self._node(DerefExpr, at, node)
            elif self._is_field_dot():
                self.advance()
                name: Token = self.cur
                if name.type != TOK_IDENT:
                    self.error("Expected field name after '.'")
                self.advance()
                node = self._node(FieldAccess, name, node, name.value)
            else:
                return node

    # Arguments of a call, the current token is '('; an empty argument is None (default value).
    def _parse_call_args(self) -> list[Any]:
        """Consumes the parentheses."""
        self.advance()
        args: list[Expr | None] = []
        while self.cur.type != TOK_RBRACE or args:
            args.append(None if self.cur.type in (TOK_DELIM, TOK_RBRACE) else self.parse_expr())
            if not self._accept(TOK_DELIM, ","):
                break
        self.expect(TOK_RBRACE)
        return args

    # ---- Statements ------------------------------------------------------------------------

    # Statements up to one of the keywords, which is not consumed.
    def _parse_block(self, *ends: str) -> list:
        """The last one is the usual end."""
        body: list = []
        while not self._at(TOK_KEYWORD, *ends):
            if self.cur.type == TOK_EOF or self.cur.type == TOK_KEYWORD and self.cur.value not in self._STATEMENTS:
                self._error_expected(ends[-1])
            body.append(self.parse_stmt())
        return body

    def parse_stmt(self) -> Any:
        """Parse a single statement or directive inside a procedure/function."""
        start: Token = self.cur
        self._reject_caret_before_type()
        if self._is_declaration_start():
            self.error("Local variable declarations must be placed before the first statement in a procedure")
        if start.type == TOK_IDENT and self._ahead(1).type == TOK_IDENT:
            self.error(f"Unknown type '{start.value}'")         # (a statement never begins with two names: a declaration)
        if self._at(TOK_OP, "."):
            return self._parse_directive()
        if start.type != TOK_KEYWORD:
            return self.parse_assign()
        self.advance()
        return self._STATEMENTS[start.value](self, start)

    # A call, name(...), or an assignment with = or one of += -= …
    def parse_assign(self) -> CallStmt | AssignStmt:
        """The target: name, name[i], name^, name.field, f()^ …, (expr)^, (expr)[i] and (s).field, each with any postfixes."""
        start: Token = self.cur
        if start.type not in (TOK_IDENT, TOK_LBRACE, TOK_STRING):
            self.error("Expected identifier or '(' in assignment target")
        target: Expr = self._parse_object(True)
        if isinstance(target, CallExpr):
            if self.cur.type in (TOK_EQU, TOK_COMPOUNDASSIGN):
                raise SyntaxError("Left side of assignment is not assignable", line=start.line, col=start.col)
            return self._node(CallStmt, start, target.name, target.args)
        if self.cur.type == TOK_COMPOUNDASSIGN:         # a op= b is a = a op b
            op = BinOp(self.cur.value)
            self.advance()
            return self._node(AssignStmt, start, target, self._node(BinaryExpr, start, target, op, self.parse_expr()))
        self.expect(TOK_EQU)
        return self._node(AssignStmt, start, target, self.parse_expr())

    # asm … end asm
    def _parse_asm(self, _start: Token) -> AsmBlock:
        """The tokenizer has read the text."""
        block: Token = self.cur
        self.advance()
        if self.handler_blocks is not None:
            self._check_no_rti(block)
            self.handler_blocks.append(block)
        return AsmBlock(block.value)

    # if … elseif … else … end
    def _parse_if(self, start: Token) -> IfStmt:
        """An ELSEIF is an IfStmt of its own, the only statement of the ELSE part; END closes all of them."""
        cond: Expr = self.parse_expr()
        then_body: list = self._parse_block("ELSEIF", "ELSE", "END")
        else_body: list = []
        following: Token = self.cur
        self.advance()
        if following.value == "ELSEIF":
            else_body = [self._parse_if(following)]
        elif following.value == "ELSE":
            else_body = self._parse_block("END")
            self.advance()
        return self._node(IfStmt, start, cond, then_body, else_body)

    # switch … case … default … end
    def _parse_switch(self, start: Token) -> SwitchStmt:
        """Labels without statements between them belong to one case (a second default is a case of its own: sema reports it)."""
        value: Expr = self.parse_expr()
        cases: list[SwitchCase] = []
        while not self._accept(TOK_KEYWORD, "END"):
            labels: list[Expr] = []
            is_default: bool = False
            while self._at(TOK_KEYWORD, "CASE") or not is_default and self._at(TOK_KEYWORD, "DEFAULT"):
                if self._accept(TOK_KEYWORD, "DEFAULT"):
                    is_default = True
                else:
                    self.advance()
                    labels.append(self.parse_expr())
            if not labels and not is_default:
                self.error("SWITCH requires CASE or DEFAULT before statements")
            cases.append(SwitchCase(labels, self._parse_block("CASE", "DEFAULT", "END"), is_default))
        return self._node(SwitchStmt, start, value, cases)

    # while … end
    def _parse_while(self, start: Token) -> WhileStmt:
        """The condition and the statements."""
        cond: Expr = self.parse_expr()
        body: list = self._parse_block("END")
        self.advance()
        return self._node(WhileStmt, start, cond, body)

    # for i = start to end [step n] … end
    def _parse_for(self, start: Token) -> ForStmt:
        """The end is not reached (FOR-1)."""
        name: Token = self.cur
        self.expect(TOK_IDENT)
        self.expect(TOK_EQU)
        first: Expr = self.parse_expr()
        self.expect(TOK_KEYWORD, "TO")
        end: Expr = self.parse_expr()
        step: Expr | None = self.parse_expr() if self._accept(TOK_KEYWORD, "STEP") else None
        body: list = self._parse_block("END")
        self.advance()
        return self._node(ForStmt, start, self._node(Identifier, name, name.value), first, end, step, body)

    # repeat … until condition
    def _parse_repeat(self, start: Token) -> RepeatUntilStmt:
        """The condition ends the loop when it is true."""
        body: list = self._parse_block("UNTIL")
        self.advance()
        return self._node(RepeatUntilStmt, start, body, self.parse_expr())

    # return [value]
    def _parse_return(self, start: Token) -> ReturnStmt:
        """The value stands in the line of RETURN: otherwise the next statement would be taken for it (LEX-13)."""
        has_value: bool = self.cur.line == start.line and self.cur.type not in (TOK_EOF, TOK_KEYWORD)
        return self._node(ReturnStmt, start, self.parse_expr() if has_value else None)

    # Keyword → what parses the rest of the statement.
    _STATEMENTS: dict[str, Callable[["Parser", Token], Any]] = {
        "ASM": _parse_asm, "IF": _parse_if, "SWITCH": _parse_switch, "WHILE": _parse_while, "FOR": _parse_for, "REPEAT": _parse_repeat,
        "RETURN": _parse_return, "BREAK": lambda self, start: self._node(BreakStmt, start),
        "CONTINUE": lambda self, start: self._node(ContinueStmt, start)}

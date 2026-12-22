# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Parser for docs/grammar.ebnf: every method reads one rule of the grammar.

Written from the grammar only: nothing here may be copied from the compiler."""
from dataclasses import fields, is_dataclass
from typing import NoReturn

from . import tree as t
from .lexer import Token
from .report import Place, Rejected

PREFIXES = frozenset(("CONST", "STATIC", "VOLATILE", "PORT"))
TYPES = frozenset(("BYTE", "WORD", "LONG"))
LEVELS = (("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!=", "<", ">", "<=", ">="), ("<<", ">>"), ("+", "-"), ("*", "/", "%"))
COMPOUND = frozenset(op + "=" for op in ("+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>"))
MAX_NESTING = 500
MAX_OPERATORS = 1000      # binary operators in one expression (PROG-8)


class Parser:
    """The tokens of one file."""

    def __init__(self, tokens: list[Token]) -> None:
        """The last token is `end`."""
        self.tokens, self.at, self.depth = tokens, 0, 0
        self.outer = 0                  # expressions inside of the expression that is read: parentheses, arguments, indices

    @property
    def now(self) -> Token:
        """The current token."""
        return self.tokens[self.at]

    # A following token.
    def ahead(self, count: int = 1) -> Token:
        """`end` behind the last one."""
        return self.tokens[min(self.at + count, len(self.tokens) - 1)]

    # True when the current token is one of these signs or reserved words.
    def sees(self, *values: str) -> bool:
        """Names never count."""
        return self.now.kind in ("sign", "word") and self.now.value in values

    # Read the current token when it is one of these signs or words.
    def accept(self, *values: str) -> Token | None:
        """None when it is another one."""
        if not self.sees(*values):
            return None
        self.at += 1
        return self.tokens[self.at - 1]

    # The same for a necessary token.
    def expect(self, *values: str) -> Token:
        """An error when it is another one."""
        return self.accept(*values) or self.fail(f"{' or '.join(values)} expected")

    # An error at the current token.
    def fail(self, text: str, rule: str = "SYNTAX") -> NoReturn:
        """With the token."""
        raise Rejected(rule, self.now.place, f"{text}, not {self.now}")

    # A name.
    def name(self) -> str:
        """Upper case."""
        if self.now.kind != "name":
            self.fail("a name expected")
        self.at += 1
        return self.tokens[self.at - 1].value

    # Modifiers behind a declaration.
    def modifiers(self) -> frozenset[str]:
        """#KEEP #ZP …"""
        found = set()
        while self.now.kind == "modifier":
            found.add(self.now.value)
            self.at += 1
        return frozenset(found)

    # ------------------------------------------------------------------------------------------------ declarations

    # program
    def program(self) -> list[t.Declaration]:
        """A declaration with several names gives several entries."""
        found: list[t.Declaration] = []
        while self.now.kind != "end":
            place = self.now.place
            if self.now.kind == "directive":
                kind, text = self.now.value
                self.at += 1
                found.append(t.Directive(place, kind, text))
            elif self.sees("PROC", "FUNC"):
                found.append(self.routine())
            elif self.sees("ENUM"):
                found.append(self.enum())
            elif self.sees("STRUCT", "UNION") or self.sees("PORT") and self.ahead().kind == "word" and self.ahead().value in ("STRUCT", "UNION"):
                found.append(self.struct())
            elif self.at_declaration():
                found += self.declaration()
            else:
                self.fail("a declaration expected")
        return found

    # True at the beginning of a variable declaration.
    def at_declaration(self, local: bool = False) -> bool:
        """A statement cannot begin with two names or with `name ^ name`.  local: in a routine, where `^byte p` is the old form of
        `byte ^p` (DECL-1)."""
        if self.sees(*PREFIXES, *TYPES) or local and self.sees("^"):
            return True
        behind = self.ahead()
        return self.now.kind == "name" and (behind.kind == "name" or behind.kind == "sign" and behind.value == "^" and self.ahead(2).kind == "name")

    # base_type
    def type_name(self) -> t.TypeName:
        """Without ^."""
        place = self.now.place
        word = self.accept(*TYPES)
        return t.TypeName(place, word.value if word else self.name())

    # declaration
    def declaration(self) -> list[t.Variable]:
        """One entry for every declarator."""
        prefixes: set[str] = set()
        while (word := self.accept(*PREFIXES)):
            prefixes.add(word.value)
        old_style = self.accept("^")                    # ^byte p: only for locals (at_declaration), only the first name
        base = self.type_name()
        found: list[t.Variable] = []
        while True:
            pointer = bool(self.accept("^")) or bool(old_style) and not found
            place = self.now.place
            variable = t.Variable(place, self.name(), t.TypeName(base.place, base.name, pointer), self.sizes(), prefixes=frozenset(prefixes))
            if self.accept("@"):
                variable.address = self.expression()
            if self.accept("="):
                variable.initial = self.expression(lists=True)
            if variable.address is None and self.accept("@"):
                variable.address = self.expression()
            found.append(variable)
            if not self.accept(","):
                break
        modifiers = self.modifiers()
        for variable in found:
            variable.modifiers = modifiers
        return found

    # array_spec
    def sizes(self) -> list[t.Expr | None]:
        """None for []."""
        found: list[t.Expr | None] = []
        while self.accept("["):
            found.append(None if self.sees("]") else self.expression())
            self.expect("]")
        return found

    # enum_decl
    def enum(self) -> t.Enum:
        """The commas are optional."""
        place = self.expect("ENUM").place
        base = "BYTE"
        if self.sees(*TYPES):                           # (a name is the name of the enum, a second one its first member: LEX-13)
            base = self.type_name().name
        name, modifiers = self.name(), self.modifiers()
        members: list[tuple[str, t.Expr | None, Place]] = []
        while not self.accept("END"):
            at = self.now.place
            member = self.name()
            members.append((member, self.expression() if self.accept("=") else None, at))
            self.accept(",")
        return t.Enum(place, name, base, members, modifiers)

    # struct_decl, union_decl
    def struct(self) -> t.Struct:
        """A field has one name."""
        port = bool(self.accept("PORT"))
        word = self.expect("STRUCT", "UNION")
        name, modifiers = self.name(), self.modifiers()
        fields: list[t.Variable] = []
        while not self.accept("END"):
            prefixes = frozenset(["PORT"]) if self.accept("PORT") else frozenset()
            type_name = self.type_name()
            type_name.pointer = bool(self.accept("^"))
            place = self.now.place
            field = t.Variable(place, self.name(), type_name, self.sizes(), prefixes=prefixes)
            if self.sees("@"):
                self.fail("a field has no address of its own", "STRUCT-4")
            field.modifiers = self.modifiers()
            fields.append(field)
        return t.Struct(word.place, name, word.value == "UNION", port, fields, modifiers)

    # proc_decl, func_decl
    def routine(self) -> t.Routine:
        """The declarations of the body come before its statements."""
        word = self.expect("PROC", "FUNC")
        result = None
        if word.value == "FUNC":
            result = self.type_name()
            result.pointer = bool(self.accept("^"))
        place = self.now.place
        name = self.name()
        self.expect("(")
        params: list[t.Variable] = []
        while not self.sees(")"):
            params.append(self.parameter())
            if not self.accept(","):
                break
        self.expect(")")
        modifiers = self.modifiers()
        if self.now.kind == "asm":
            text = self.now.value
            self.at += 1
            self.expect("END")
            return t.Routine(place, name, result, params, modifiers, [], [], text)
        variables: list[t.Variable] = []
        while self.at_declaration(local=True):
            variables += self.declaration()
        body = self.statements("END")
        self.expect("END")
        return t.Routine(place, name, result, params, modifiers, variables, body)

    # param
    def parameter(self) -> t.Variable:
        """byte a[] is byte ^a"""
        prefixes = frozenset(["CONST"]) if self.accept("CONST") else frozenset()
        type_name = self.type_name()
        type_name.pointer = bool(self.accept("^"))
        place = self.now.place
        name = self.name()
        if self.accept("["):
            self.expect("]")
            if type_name.pointer:
                raise Rejected("PTR-12", place, "a parameter cannot be a pointer to pointers")
            type_name.pointer = True
        initial = self.expression(lists=True) if self.accept("=") else None
        return t.Variable(place, name, type_name, initial=initial, prefixes=prefixes)

    # ------------------------------------------------------------------------------------------------ statements

    # Statements up to one of these words.
    def statements(self, *ends: str) -> list[t.Statement]:
        """The word is not read."""
        found: list[t.Statement] = []
        while not self.sees(*ends):
            if self.at_declaration(local=True):
                self.fail("all declarations come before the first statement", "DECL-7")
            found.append(self.statement())
        return found

    # statement
    def statement(self) -> t.Statement:
        """One of them."""
        token, place = self.now, self.now.place
        if token.kind == "directive":
            kind, text = token.value
            if kind not in ("ERROR", "WARNING", "INFO"):
                self.fail("this directive stands outside of routines", "MOD-4" if kind == "INCLUDE" else "DIR-8")
            self.at += 1
            return t.Message(place, kind, text)
        if token.kind != "word":
            return self.assignment()
        self.at += 1
        match token.value:
            case "IF":
                return self.conditional(place)
            case "WHILE":
                condition = self.expression()
                body = self.statements("END")
                self.expect("END")
                return t.While(place, condition, body)
            case "REPEAT":
                body = self.statements("UNTIL")
                self.expect("UNTIL")
                return t.Repeat(place, body, self.expression())
            case "FOR":
                return self.loop(place)
            case "SWITCH":
                return self.switch(place)
            case "BREAK" | "CONTINUE":
                return t.Jump(place, token.value)
            case "RETURN":
                value = self.now.kind in ("name", "number", "text") or self.sees("(", "{", "-", "!", "~", "@")
                return t.Return(place, self.expression(lists=True) if value and self.now.place.line == place.line else None)
            case "ASM" if self.now.kind == "asm":
                text = self.now.value
                self.at += 1
                self.expect("END")
                return t.Asm(place, text)
        self.at -= 1
        self.fail("a statement expected")

    # assignment, call_stmt
    def assignment(self) -> t.Statement:
        """Both begin with a postfix expression."""
        place, first = self.now.place, self.now
        target = self.postfix()
        if self.accept("="):
            return t.Assign(place, target, "", self.expression(lists=True))
        if self.now.kind == "sign" and self.now.value in COMPOUND:
            self.at += 1
            return t.Assign(place, target, self.tokens[self.at - 1].value[:-1], self.expression())
        if isinstance(target, t.Call) and not (first.kind == "sign" and first.value == "("):     # (a call in parentheses is no statement)
            return t.CallStatement(place, target)
        self.fail("= expected")

    # if_stmt
    def conditional(self, place: Place) -> t.If:
        """Behind `if`."""
        parts: list[tuple[t.Expr | None, list[t.Statement]]] = [(self.expression(), self.statements("ELSEIF", "ELSE", "END"))]
        while self.accept("ELSEIF"):
            parts.append((self.expression(), self.statements("ELSEIF", "ELSE", "END")))
        if self.accept("ELSE"):
            parts.append((None, self.statements("END")))
        self.expect("END")
        return t.If(place, parts)

    # for_stmt
    def loop(self, place: Place) -> t.For:
        """Behind `for`."""
        variable = t.Name(self.now.place, self.name())
        self.expect("=")
        start = self.expression()
        self.expect("TO")
        bound = self.expression()
        step = self.expression() if self.accept("STEP") else None
        body = self.statements("END")
        self.expect("END")
        return t.For(place, variable, start, bound, step, body)

    # switch_stmt
    def switch(self, place: Place) -> t.Switch:
        """Behind `switch`."""
        value = self.expression()
        clauses: list[tuple[t.Expr | None, list[t.Statement]]] = []
        while not self.accept("END"):
            word = self.expect("CASE", "DEFAULT")
            label = self.expression() if word.value == "CASE" else None
            clauses.append((label, self.statements("CASE", "DEFAULT", "END")))
        return t.Switch(place, value, clauses)

    # ------------------------------------------------------------------------------------------------ expressions

    # expression
    def expression(self, lists: bool = False, level: int = 0) -> t.Expr:
        """lists: a list { … } is possible as the whole value; every value of a list is an expression of its own."""
        if lists and self.sees("{"):
            return self.list()
        if level == 0:
            place = self.now.place
            self.outer += 1
            try:
                found = self.expression(level=-1)
            finally:
                self.outer -= 1
            if not self.outer and operators(found) > MAX_OPERATORS:
                raise Rejected("PROG-8", place, f"an expression has at most {MAX_OPERATORS} operators")
            return found
        level = max(level, 0)
        if level == len(LEVELS):
            return self.unary()
        left = self.expression(level=level + 1)
        while self.now.kind == "sign" and self.now.value in LEVELS[level]:
            op = self.now
            self.at += 1
            left = t.Binary(op.place, op.value, left, self.expression(level=level + 1))
        return left

    # array_init
    def list(self) -> t.List:
        """A comma behind the last value is possible."""
        place = self.expect("{").place
        if self.accept("."):
            name = self.name()
            self.expect("=")
            values = [self.expression(lists=True)]
            self.accept(",")
            self.expect("}")
            return t.List(place, values, name)
        values = []
        while not self.sees("}"):
            values.append(self.expression(lists=True))
            if not self.accept(","):
                break
        self.expect("}")
        return t.List(place, values)

    # unary
    def unary(self) -> t.Expr:
        """Several signs are possible: !!x"""
        op = self.accept("-", "!", "~", "@")
        if not op:
            return self.postfix()
        self.depth += 1
        if self.depth > MAX_NESTING:
            raise Rejected("PROG-8", op.place, "too many unary operators and parentheses")
        operand = self.unary()
        self.depth -= 1
        return t.Unary(op.place, op.value, operand)

    # postfix_expr
    def postfix(self) -> t.Expr:
        """Elements, fields, dereferences and calls in any order."""
        literal = self.now.kind == "number"                 # (257) is no number literal: ^ behind it can be a dereference
        callable_ = self.now.kind == "name"                 # only a name right in front of ( is called, not (b) or a[0]
        value = self.primary()
        while True:
            place = self.now.place
            if self.accept("["):
                value = t.Index(place, value, self.expression())
                self.expect("]")
                literal = callable_ = False
            elif self.accept("."):
                value = t.Field(self.now.place, value, self.name())
                literal = callable_ = False
            elif self.sees("^") and not literal and not self.is_exclusive_or():
                self.at += 1
                value = t.Deref(place, value)
            elif callable_ and isinstance(value, t.Name) and self.sees("(") and place.line == value.place.line:
                value = t.Call(value.place, value.name, self.arguments())
                callable_ = False
            else:
                return value

    # True when ^ is an operator.
    def is_exclusive_or(self) -> bool:
        """When an operand follows in the same line (grammar.ebnf, caret disambiguation)."""
        behind = self.ahead()
        return behind.place.line == self.now.place.line and (
            behind.kind in ("name", "number") or behind.kind == "sign" and behind.value in ("(", "~", "!", "@"))

    # Arguments of a call with their parentheses.
    def arguments(self) -> list[t.Expr | None]:
        """f(1,,3): an empty one is None."""
        self.expect("(")
        if self.accept(")"):
            return []
        found: list[t.Expr | None] = []
        while True:
            found.append(None if self.sees(",", ")") else self.expression(lists=True))
            if not self.accept(","):
                break
        self.expect(")")
        return found

    # primary_atom
    def primary(self) -> t.Expr:
        """A value without operators."""
        token = self.now
        if token.kind in ("number", "text", "name"):
            self.at += 1
            return {"number": t.Number, "text": t.Text, "name": t.Name}[token.kind](token.place, token.value)
        if self.accept("("):
            self.depth += 1
            if self.depth > MAX_NESTING:
                raise Rejected("PROG-8", token.place, "too many parentheses")
            value = self.expression()
            self.expect(")")
            self.depth -= 1
            return value
        self.fail("a value expected")


# Number of binary operators of an expression, without recursion.
def operators(expr: t.Expr) -> int:
    """Also those of its arguments and indices."""
    count, todo = 0, [expr]
    while todo:
        node = todo.pop()
        if isinstance(node, (list, tuple)):
            todo.extend(node)
        elif is_dataclass(node):
            count += isinstance(node, t.Binary)
            todo.extend(getattr(node, f.name) for f in fields(node))
    return count

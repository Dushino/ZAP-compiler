/**
 * Prism.js language definition for ZAP! — a high-level language that compiles
 * to 6502/65C02 assembly for Atari 8-bit systems.
 *
 * Derived from the VS Code TextMate grammar at
 *   IDE_Integration/dushino.zap-language/syntaxes/zap.tmLanguage.json
 *
 * ZAP! is case-insensitive for keywords and identifiers, so every pattern
 * below uses the /i flag.
 *
 * Usage: load after prism.js, then fenced code blocks tagged ```zap will be
 * highlighted automatically by Prism.highlightAll().  Blocks tagged
 * ```zap-syntax (the form of a statement with placeholders such as
 * [optional] or a | b) get the same colours, but
 * generated_tests/docs/check_docs.py does not compile them.
 */
(function (Prism) {
    Prism.languages.zap = {
        // Block comments — /* ... */ — must come before line comments because
        // a `;` inside `/* */` is part of the comment body.
        'comment': [
            {
                pattern: /\/\*[\s\S]*?\*\//,
                greedy: true
            },
            {
                // Line comment: ; to end of line
                pattern: /;.*/,
                greedy: true
            }
        ],

        // Double-quoted strings with backslash escapes
        'string': {
            pattern: /"(?:\\[\s\S]|[^"\\])*"/,
            greedy: true
        },

        // Preprocessor directives: .define, .ifdef, .include, .module, etc.
        // Behind a name, `]`, `)` or `^` it is a member (Response.Error, s.info), in front of = a field of a union
        'zap-preprocessor': {
            pattern: /(^|[^\w\])^])\.(?:ifdef|ifndef|else|endif|define|undef|module|include|incbin|error|warning|info)\b(?!\s*=)/i,
            lookbehind: true,
            alias: 'keyword'
        },

        // Attributes: #PORT, #RD, #WR, #KEEP, #EXPORT, #NOEXPORT, #ASM, #INTERRUPT, #COPY, #ZP, #BSS
        'zap-attribute': {
            pattern: /#(?:PORT|RD|WR|KEEP|EXPORT|NOEXPORT|ASM|INTERRUPT|COPY|ZP|BSS)\b/i,
            alias: 'important'
        },

        // Storage types — must come before generic keywords so they get their
        // own color.
        'zap-type': {
            pattern: /\b(?:byte|word|long)\b/i,
            alias: 'class-name'
        },

        // Prefixes of a declaration (tokenizer.TYPEMOD)
        'zap-storage': {
            pattern: /\b(?:const|static|volatile|port)\b/i,
            alias: 'keyword'
        },

        // Keywords (tokenizer.KEYWORDS) and the built-in functions
        'keyword': {
            pattern: /\b(?:if|else|elseif|switch|case|default|break|continue|while|repeat|until|for|to|step|proc|func|end|asm|return|struct|union|enum|peek|poke|low|high|loww|highw|sizeof)\b/i
        },

        // Hex: $FF or 0xFF
        // Binary: %0101 or 0b0101
        // Decimal: plain integer
        'number': [
            {
                pattern: /\$[0-9A-Fa-f]+\b/,
                alias: 'hex'
            },
            {
                pattern: /\b0x[0-9A-Fa-f]+\b/,
                alias: 'hex'
            },
            {
                // behind a value % is the operator: a%10
                pattern: /(^|[^\w)\]])%[01]+\b/,
                lookbehind: true,
                alias: 'binary'
            },
            {
                pattern: /\b0b[01]+\b/,
                alias: 'binary'
            },
            {
                // Character literal 'c' — treat as a number-ish constant
                pattern: /'(?:\\.|[^'\\])'/,
                alias: 'char'
            },
            {
                pattern: /\b\d+\b/
            }
        ],

        // Function calls: identifier immediately followed by `(`
        'function': {
            pattern: /\b[A-Za-z_][A-Za-z0-9_]*(?=\s*\()/
        },

        // Address-of operator @identifier or @$address
        'zap-address': {
            pattern: /@(?:\$[0-9A-Fa-f]+|[A-Za-z_][A-Za-z0-9_]*)?/,
            alias: 'symbol'
        },

        // Operators — order matters, longer matches first
        'operator': /<<=|>>=|==|!=|<=|>=|&&|\|\||<<|>>|\+=|-=|\*=|\/=|%=|&=|\|=|\^=|[+\-*/%&|^~<>=!]/,

        // Punctuation
        'punctuation': /[{}[\];(),.:^]/
    };

    // Allow ```zap and ```ZAP to both work (Prism normalizes to lowercase but
    // add an explicit alias just in case).
    Prism.languages.ZAP = Prism.languages.zap;
    // Syntax forms with placeholders: highlighted, not compiled by check_docs.py
    Prism.languages['zap-syntax'] = Prism.languages.zap;
})(Prism);

// The author of this software stands in solidarity with 🇺🇦 Ukraine.
// We believe in a world where international borders are respected and human rights are upheld.
// We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
//
// PDF files of the documentation, as the VS Code extension "Markdown PDF" (yzane.markdown-pdf) makes them:
//
//     node make_pdf.js docs/STDLIB.md …        writes docs/STDLIB.pdf …  (`make pdf`: those whose .md file is newer)
//
// The extension itself does the work, without VS Code: it gets the few functions of the editor that it asks for, and its default settings.
// Needed: Node.js, the extension in ~/.vscode/extensions and Chrome.  Ends with status 1 when a file could not be written.
"use strict";
const fs = require("fs");
const os = require("os");
const path = require("path");
const { pathToFileURL } = require("url");
const Module = require("module");

const WEBSITE = "https://dushino.github.io/ZAP-compiler/";
const REPOSITORY = "https://github.com/Dushino/ZAP-compiler/blob/main/";
const ROOT = __dirname;

// The newest installed version of the extension.
function extensionFolder() {
    const all = path.join(os.homedir(), ".vscode", "extensions");
    const found = (fs.existsSync(all) ? fs.readdirSync(all) : []).filter((name) => name.startsWith("yzane.markdown-pdf-"));
    found.sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
    if (!found.length) {
        throw new Error("the VS Code extension yzane.markdown-pdf is not installed");
    }
    return path.join(all, found[found.length - 1]);
}

// Default settings of the extension: { "margin": { "top": "1.5cm", … }, … }.
function defaultSettings(manifest) {
    const settings = {};
    for (const group of [manifest.contributes.configuration].flat()) {
        for (const [name, { default: value }] of Object.entries(group.properties)) {
            const keys = name.split(".").slice(1);              // (without "markdown-pdf")
            const last = keys.pop();
            keys.reduce((place, key) => (place[key] ??= {}), settings)[last] = value;
        }
    }
    settings.chromium.autoDownload = false;
    settings.mermaidServer = "";                                // no diagrams: nothing is loaded from the network
    return settings;
}

// The text for a reader of the PDF file.
function documentText(file) {
    // Without the tags for the website; links to other files lead to the website or to the repository: a PDF file has only absolute
    // links, a relative one would become file:///home/….
    let code = false;
    return fs.readFileSync(file, "utf8").split("\n").filter((line) => !/^\{% (end)?raw %\}$/.test(line)).map((line) => {
        if (/^\s*(```|~~~)/.test(line)) {
            code = !code;
        }
        return code ? line : line.replace(/\]\((?![a-z]+:|#)([^)#\s]+)(#[^)\s]*)?\)/g, (_, target, anchor = "") => {
            const name = path.relative(ROOT, path.resolve(path.dirname(file), target)).split(path.sep).join("/");
            const page = name.match(/^docs\/([^/]+)\.md$/);
            return `](${page ? `${WEBSITE}${page[1] === "index" ? "" : `${page[1]}.html`}` : REPOSITORY + name}${anchor})`;
        });
    }).join("\n");
}

// What the extension asks the editor for.
function editorFor(settings, commands, problems) {
    const problem = (text) => {
        problems.push(text);
        return Promise.resolve(undefined);
    };
    const log = { info() {}, warn() {}, error() {}, debug() {}, trace() {}, append() {}, appendLine() {}, show() {}, clear() {}, dispose() {} };
    return {
        version: "make_pdf",
        env: { language: "en", openExternal() {} },
        ProgressLocation: { Notification: 15 },
        Uri: {
            file: (name) => ({ scheme: "file", fsPath: name, toString: () => pathToFileURL(name).href }),
            parse: (text) => ({ scheme: text.split(":")[0], toString: () => text }),
        },
        commands: { registerCommand: (name, action) => (commands[name] = action, { dispose() {} }), executeCommand() {} },
        workspace: {
            getConfiguration: (section) => ({ ...(section === "markdown-pdf" ? settings : {}), get: (name) => section === "markdown-pdf" ? settings[name] : undefined }),
            getWorkspaceFolder: () => ({ uri: { fsPath: ROOT } }),
            onDidSaveTextDocument: () => ({ dispose() {} }),
        },
        window: {
            activeTextEditor: undefined,
            createOutputChannel: () => log,
            setStatusBarMessage: () => ({ dispose() {} }),
            showInformationMessage: () => Promise.resolve(undefined),
            showWarningMessage: problem,
            showErrorMessage: problem,
            withProgress: (_, action) => action(),
        },
    };
}

// Convert the files one after the other.
async function main(files) {
    if (!files.length) {
        throw new Error("usage: node make_pdf.js FILE.md …");
    }
    const folder = extensionFolder();
    const manifest = JSON.parse(fs.readFileSync(path.join(folder, "package.json"), "utf8"));
    const commands = {}, problems = [];
    const editor = editorFor(defaultSettings(manifest), commands, problems);
    const load = Module._load;
    Module._load = (name, ...rest) => (name === "vscode" ? editor : load(name, ...rest));
    const extension = require(path.join(folder, manifest.main));
    extension.activate({ subscriptions: [], extensionPath: folder, extension: { packageJSON: manifest }, globalStorageUri: { fsPath: path.join(os.tmpdir(), "make_pdf") } });
    for (const name of files) {
        const file = path.resolve(name), pdf = file.replace(/\.md$/, ".pdf");
        const before = fs.existsSync(pdf) ? fs.statSync(pdf).mtimeMs : 0;
        editor.window.activeTextEditor = { document: { languageId: "markdown", uri: editor.Uri.file(file), isUntitled: false, getText: () => documentText(file) } };
        await commands["extension.markdown-pdf.pdf"]();
        if (problems.length || !fs.existsSync(pdf) || fs.statSync(pdf).mtimeMs <= before) {
            throw new Error(`${name}: ${problems.join("; ") || "no PDF file was written"}`);
        }
        console.log(`${path.relative(process.cwd(), pdf)}  ${Math.round(fs.statSync(pdf).size / 1024)} KB`);
    }
}

main(process.argv.slice(2)).then(() => process.exit(0), (error) => {
    console.error(`❌ ${error.message}`);
    process.exit(1);
});

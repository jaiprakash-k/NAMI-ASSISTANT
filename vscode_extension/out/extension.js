"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
var __awaiter = (this && this.__awaiter) || function (thisArg, _arguments, P, generator) {
    function adopt(value) { return value instanceof P ? value : new P(function (resolve) { resolve(value); }); }
    return new (P || (P = Promise))(function (resolve, reject) {
        function fulfilled(value) { try { step(generator.next(value)); } catch (e) { reject(e); } }
        function rejected(value) { try { step(generator["throw"](value)); } catch (e) { reject(e); } }
        function step(result) { result.done ? resolve(result.value) : adopt(result.value).then(fulfilled, rejected); }
        step((generator = generator.apply(thisArg, _arguments || [])).next());
    });
};
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.deactivate = exports.activate = void 0;
const vscode = __importStar(require("vscode"));
const ws_1 = __importDefault(require("ws"));
const axios_1 = __importDefault(require("axios"));
const fs = __importStar(require("fs"));
const path = __importStar(require("path"));
let ws = null;
let bridgeSecret = undefined;
let bridgeUrl = 'ws://localhost:3000/ws';
let pollUrl = 'http://localhost:3000/poll';
let pollingInterval = null;
let statusBarItem;
function activate(context) {
    console.log('Nami Bridge is active');
    statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    statusBarItem.command = 'nami.connectBridge';
    context.subscriptions.push(statusBarItem);
    // Load secret from workspace state or prompt
    bridgeSecret = context.workspaceState.get('namiBridgeSecret');
    context.subscriptions.push(vscode.commands.registerCommand('nami.connectBridge', () => __awaiter(this, void 0, void 0, function* () {
        if (!bridgeSecret) {
            bridgeSecret = yield vscode.window.showInputBox({
                prompt: 'Enter Bridge Shared Secret (from .env)',
                password: true
            });
            if (bridgeSecret) {
                context.workspaceState.update('namiBridgeSecret', bridgeSecret);
            }
            else {
                return; // Cancelled
            }
        }
        connectToBridge(bridgeSecret);
    })));
    context.subscriptions.push(vscode.commands.registerCommand('nami.disconnectBridge', () => {
        if (ws) {
            ws.close();
        }
        if (pollingInterval) {
            clearInterval(pollingInterval);
            pollingInterval = null;
        }
        updateStatus(false);
        vscode.window.showInformationMessage('Nami Bridge Disconnected');
    }));
    // Auto-connect if secret exists
    if (bridgeSecret) {
        connectToBridge(bridgeSecret);
    }
    else {
        updateStatus(false);
    }
}
exports.activate = activate;
function updateStatus(connected) {
    if (connected) {
        statusBarItem.text = '$(radio-tower) Nami Connected';
        statusBarItem.tooltip = 'Connected to Nami Bridge';
        statusBarItem.show();
    }
    else {
        statusBarItem.text = '$(plug) Nami Disconnected';
        statusBarItem.tooltip = 'Click to connect to Nami Bridge';
        statusBarItem.show();
    }
}
function connectToBridge(secret) {
    if (ws) {
        ws.close();
    }
    try {
        const url = `${bridgeUrl}?secret=${secret}`;
        ws = new ws_1.default(url);
        ws.on('open', () => {
            console.log('Connected to Bridge WS');
            updateStatus(true);
            vscode.window.showInformationMessage('Nami Bridge Connected');
            // Stop polling if we were polling
            if (pollingInterval) {
                clearInterval(pollingInterval);
                pollingInterval = null;
            }
        });
        ws.on('message', (data) => __awaiter(this, void 0, void 0, function* () {
            try {
                const cmd = JSON.parse(data.toString());
                yield handleCommand(cmd);
            }
            catch (e) {
                console.error('Error handling message', e);
            }
        }));
        ws.on('close', () => {
            console.log('Bridge WS Closed');
            updateStatus(false);
            // Fallback to polling
            startPolling(secret);
        });
        ws.on('error', (e) => {
            console.error('Bridge WS Error', e);
            updateStatus(false);
        });
    }
    catch (e) {
        console.error('Connection failed', e);
        startPolling(secret);
    }
}
function startPolling(secret) {
    if (pollingInterval) {
        return;
    }
    console.log('Starting polling fallback...');
    pollingInterval = setInterval(() => __awaiter(this, void 0, void 0, function* () {
        try {
            const res = yield axios_1.default.post(pollUrl, {}, {
                headers: { 'X-BRIDGE-SECRET': secret }
            });
            if (res.data.ok && res.data.command) {
                yield handleCommand(res.data.command);
            }
        }
        catch (e) {
            // console.error('Poll failed', e); // Quiet poll fail
        }
    }), 2000);
}
function handleCommand(cmd) {
    return __awaiter(this, void 0, void 0, function* () {
        console.log('Handling command:', cmd);
        const { action, code, filename, overwrite, cursor_insert, id } = cmd;
        if (action !== 'write_code') {
            return;
        }
        try {
            let success = false;
            let reason = '';
            if (filename) {
                // File operation
                const workspaceFolders = vscode.workspace.workspaceFolders;
                if (!workspaceFolders) {
                    vscode.window.showErrorMessage('No workspace open to write file.');
                    sendAck(id, 'error', 'No workspace open');
                    return;
                }
                const rootPath = workspaceFolders[0].uri.fsPath;
                const fullPath = path.isAbsolute(filename) ? filename : path.join(rootPath, filename);
                const fileUri = vscode.Uri.file(fullPath);
                const fileExists = fs.existsSync(fullPath);
                if (fileExists && overwrite) {
                    const choice = yield vscode.window.showWarningMessage(`Nami wants to overwrite: ${filename}. Allow?`, { modal: true }, 'Allow', 'Deny');
                    if (choice === 'Allow') {
                        yield vscode.workspace.fs.writeFile(fileUri, Buffer.from(code));
                        success = true;
                    }
                    else {
                        reason = 'User denied overwrite';
                    }
                }
                else if (fileExists && !overwrite) {
                    // Create untitled
                    const doc = yield vscode.workspace.openTextDocument({ content: code, language: 'typescript' }); // Guess language or plain text
                    yield vscode.window.showTextDocument(doc);
                    success = true; // Still success, just different output
                }
                else {
                    // New file
                    // Confirm creation? Maybe less risky than overwrite, but nice to be safe.
                    // Spec says "ask user to confirm" for creating file if it does not exist.
                    const choice = yield vscode.window.showInformationMessage(`Nami wants to create file: ${filename}. Allow?`, 'Allow', 'Deny');
                    if (choice === 'Allow') {
                        // Ensure directory exists
                        const dir = path.dirname(fullPath);
                        if (!fs.existsSync(dir)) {
                            fs.mkdirSync(dir, { recursive: true });
                        }
                        yield vscode.workspace.fs.writeFile(fileUri, Buffer.from(code));
                        success = true;
                        // Open it
                        const doc = yield vscode.workspace.openTextDocument(fileUri);
                        yield vscode.window.showTextDocument(doc);
                    }
                    else {
                        reason = 'User denied creation';
                    }
                }
            }
            else {
                // No filename provided
                const editor = vscode.window.activeTextEditor;
                if (editor && cursor_insert) {
                    // Insert at cursor
                    yield editor.edit(editBuilder => {
                        editBuilder.insert(editor.selection.active, code);
                    });
                    success = true;
                }
                else {
                    // Open new untitled
                    const doc = yield vscode.workspace.openTextDocument({ content: code });
                    yield vscode.window.showTextDocument(doc);
                    success = true;
                }
            }
            if (success) {
                sendAck(id, 'ok');
            }
            else {
                sendAck(id, 'denied', reason);
            }
        }
        catch (e) {
            console.error('Error executing command', e);
            sendAck(id, 'error', e.message);
        }
    });
}
function sendAck(id, status, reason) {
    const payload = { type: 'ack', id, status, reason };
    if (ws && ws.readyState === ws_1.default.OPEN) {
        ws.send(JSON.stringify(payload));
    }
}
function deactivate() {
    if (ws) {
        ws.close();
    }
    if (pollingInterval) {
        clearInterval(pollingInterval);
    }
}
exports.deactivate = deactivate;
//# sourceMappingURL=extension.js.map
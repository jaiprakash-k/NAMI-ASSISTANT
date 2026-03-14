import * as vscode from 'vscode';
import WebSocket from 'ws';
import axios from 'axios';
import * as fs from 'fs';
import * as path from 'path';

let ws: WebSocket | null = null;
let bridgeSecret: string | undefined = undefined;
let bridgeUrl = 'ws://localhost:3000/ws';
let pollUrl = 'http://localhost:3000/poll';
let pollingInterval: NodeJS.Timer | null = null;
let statusBarItem: vscode.StatusBarItem;

export function activate(context: vscode.ExtensionContext) {
    console.log('Nami Bridge is active');

    statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    statusBarItem.command = 'nami.connectBridge';
    context.subscriptions.push(statusBarItem);

    // Load secret from workspace state or prompt
    bridgeSecret = context.workspaceState.get('namiBridgeSecret');

    context.subscriptions.push(vscode.commands.registerCommand('nami.connectBridge', async () => {
        if (!bridgeSecret) {
            bridgeSecret = await vscode.window.showInputBox({
                prompt: 'Enter Bridge Shared Secret (from .env)',
                password: true
            });
            if (bridgeSecret) {
                context.workspaceState.update('namiBridgeSecret', bridgeSecret);
            } else {
                return; // Cancelled
            }
        }
        connectToBridge(bridgeSecret);
    }));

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
    } else {
        updateStatus(false);
    }
}

function updateStatus(connected: boolean) {
    if (connected) {
        statusBarItem.text = '$(radio-tower) Nami Connected';
        statusBarItem.tooltip = 'Connected to Nami Bridge';
        statusBarItem.show();
    } else {
        statusBarItem.text = '$(plug) Nami Disconnected';
        statusBarItem.tooltip = 'Click to connect to Nami Bridge';
        statusBarItem.show();
    }
}

function connectToBridge(secret: string) {
    if (ws) { ws.close(); }

    try {
        const url = `${bridgeUrl}?secret=${secret}`;
        ws = new WebSocket(url);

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

        ws.on('message', async (data: string) => {
            try {
                const cmd = JSON.parse(data.toString());
                await handleCommand(cmd);
            } catch (e) {
                console.error('Error handling message', e);
            }
        });

        ws.on('close', () => {
            console.log('Bridge WS Closed');
            updateStatus(false);
            // Fallback to polling
            startPolling(secret);
        });

        ws.on('error', (e: Error) => {
            console.error('Bridge WS Error', e);
            updateStatus(false);
        });

    } catch (e) {
        console.error('Connection failed', e);
        startPolling(secret);
    }
}

function startPolling(secret: string) {
    if (pollingInterval) { return; }
    console.log('Starting polling fallback...');

    pollingInterval = setInterval(async () => {
        try {
            const res = await axios.post(pollUrl, {}, {
                headers: { 'X-BRIDGE-SECRET': secret }
            });

            if (res.data.ok && res.data.command) {
                await handleCommand(res.data.command);
            }
        } catch (e) {
            // console.error('Poll failed', e); // Quiet poll fail
        }
    }, 2000);
}

async function handleCommand(cmd: any) {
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
                const choice = await vscode.window.showWarningMessage(
                    `Nami wants to overwrite: ${filename}. Allow?`,
                    { modal: true },
                    'Allow', 'Deny'
                );

                if (choice === 'Allow') {
                    await vscode.workspace.fs.writeFile(fileUri, Buffer.from(code));
                    success = true;
                } else {
                    reason = 'User denied overwrite';
                }
            } else if (fileExists && !overwrite) {
                // Create untitled
                const doc = await vscode.workspace.openTextDocument({ content: code, language: 'typescript' }); // Guess language or plain text
                await vscode.window.showTextDocument(doc);
                success = true; // Still success, just different output
            } else {
                // New file
                // Confirm creation? Maybe less risky than overwrite, but nice to be safe.
                // Spec says "ask user to confirm" for creating file if it does not exist.
                const choice = await vscode.window.showInformationMessage(
                    `Nami wants to create file: ${filename}. Allow?`,
                    'Allow', 'Deny'
                );

                if (choice === 'Allow') {
                    // Ensure directory exists
                    const dir = path.dirname(fullPath);
                    if (!fs.existsSync(dir)) {
                        fs.mkdirSync(dir, { recursive: true });
                    }

                    await vscode.workspace.fs.writeFile(fileUri, Buffer.from(code));
                    success = true;
                    // Open it
                    const doc = await vscode.workspace.openTextDocument(fileUri);
                    await vscode.window.showTextDocument(doc);
                } else {
                    reason = 'User denied creation';
                }
            }

        } else {
            // No filename provided
            const editor = vscode.window.activeTextEditor;

            if (editor && cursor_insert) {
                // Insert at cursor
                await editor.edit(editBuilder => {
                    editBuilder.insert(editor.selection.active, code);
                });
                success = true;
            } else {
                // Open new untitled
                const doc = await vscode.workspace.openTextDocument({ content: code });
                await vscode.window.showTextDocument(doc);
                success = true;
            }
        }

        if (success) {
            sendAck(id, 'ok');
        } else {
            sendAck(id, 'denied', reason);
        }

    } catch (e: any) {
        console.error('Error executing command', e);
        sendAck(id, 'error', e.message);
    }
}

function sendAck(id: string, status: string, reason?: string) {
    const payload = { type: 'ack', id, status, reason };
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(payload));
    }
}

export function deactivate() {
    if (ws) { ws.close(); }
    if (pollingInterval) { clearInterval(pollingInterval); }
}

export interface DispatchCommand {
    cmd: string[];
    stdin: string;
}

/**
 * Build the spawn command for a backend. The prompt is returned separately and
 * must be written to the subprocess stdin so untrusted prompt text can never be
 * parsed as a CLI option (e.g. `--dangerously-skip-permissions`).
 */
export function buildDispatchCommand(
    backend: string,
    prompt: string,
    options: { model?: string } = {},
): DispatchCommand {
    if (backend === "ollama") {
        const ollamaPath = Bun.which("ollama") ?? "ollama";
        const model = String(options.model ?? "llama3.2:1b");
        return { cmd: [ollamaPath, "run", model], stdin: prompt };
    }
    if (backend === "claude") {
        const claudePath = Bun.which("claude") ?? "claude";
        return { cmd: [claudePath, "-p", "--output-format", "stream-json"], stdin: prompt };
    }
    if (backend === "gemini") {
        const geminiPath = Bun.which("gemini") ?? "gemini";
        return { cmd: [geminiPath, "-m", "gemini-2.5-flash", "--output-format", "text"], stdin: prompt };
    }
    throw new Error(`Unknown backend: ${backend}`);
}

import { expect, test } from "bun:test";
import { buildDispatchCommand } from "./dispatch-command.ts";

const DANGEROUS_PROMPT = "--dangerously-skip-permissions";

for (const backend of ["claude", "gemini", "ollama"]) {
    test(`${backend}: leading-dash prompt is sent over stdin, not as argv`, () => {
        const { cmd, stdin } = buildDispatchCommand(backend, DANGEROUS_PROMPT);
        expect(stdin).toBe(DANGEROUS_PROMPT);
        expect(cmd).not.toContain(DANGEROUS_PROMPT);
    });
}

test("ollama: prompt text never appears in argv", () => {
    const { cmd, stdin } = buildDispatchCommand("ollama", "hello world", { model: "llama3.2:1b" });
    expect(stdin).toBe("hello world");
    expect(cmd).not.toContain("hello world");
    expect(cmd).toContain("llama3.2:1b");
});

test("unknown backend is rejected", () => {
    expect(() => buildDispatchCommand("nope", "hi")).toThrow(/Unknown backend/);
});

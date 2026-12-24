import { expect, test } from "bun:test";
import { HOST } from "./config.ts";

test("server binds loopback by default", () => {
    // PAI_PM_HOST is unset in the default test invocation.
    if (!process.env.PAI_PM_HOST) {
        expect(HOST).toBe("127.0.0.1");
    }
});
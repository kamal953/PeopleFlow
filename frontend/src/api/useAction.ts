import { useRef, useState } from "react";
import { notify } from "../components/toast";
import { ActionKeys, ApiError } from "./client";

/**
 * Runs a mutating API call with one idempotency key per user action.
 * `signature` identifies the action (target + action + body): the same
 * signature reuses its key after a network failure, and the key is dropped
 * once the server has answered. `success` is shown as a toast when it works;
 * errors are returned in `error` for the caller to show next to its form.
 */
export function useAction() {
  const keys = useRef(new ActionKeys());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run<T>(
    signature: string,
    call: (key: string) => Promise<T>,
    success?: string,
  ): Promise<T | undefined> {
    const key = keys.current.keyFor(signature);
    setBusy(true);
    setError(null);
    try {
      const result = await call(key);
      keys.current.settle(signature);
      if (success) notify(success);
      return result;
    } catch (err) {
      if (err instanceof ApiError) keys.current.settle(signature);
      setError(err instanceof Error ? err.message : "Action failed");
      return undefined;
    } finally {
      setBusy(false);
    }
  }

  return { run, busy, error, setError };
}

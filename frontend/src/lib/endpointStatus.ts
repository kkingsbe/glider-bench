import type { Api, EndpointModel, EndpointProfile } from "../legacy/api.js";
import { modelName, shortUrl } from "../legacy/format.js";

export const ENDPOINT_STATUS_KEY = ["endpoint-status"] as const;
const DEFAULT_TITLE = "Manage endpoints";

/** What the app-bar chip is built from. `unreachable` means the endpoint list itself failed. */
export type EndpointStatus =
  | { kind: "checking" }
  | { kind: "unreachable" }
  | { kind: "none" }
  | { kind: "ok"; profile: EndpointProfile; models: EndpointModel[] }
  | { kind: "error"; profile: EndpointProfile; message: string };

export interface EndpointStatusView {
  className: string;
  label: string;
  title: string;
}

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

/** The profile last used in the New run dialog, else the first one. */
export function pickProfile(
  profiles: EndpointProfile[],
  lastUsed: string | null | undefined,
): EndpointProfile | undefined {
  return profiles.find((p) => p.name === lastUsed) ?? profiles[0];
}

export function endpointStatusView(status: EndpointStatus): EndpointStatusView {
  switch (status.kind) {
    case "checking":
      return { className: "ep-status", label: "Checking endpoint…", title: DEFAULT_TITLE };
    case "unreachable":
      return {
        className: "ep-status bad",
        label: "Mission Control unreachable",
        title: DEFAULT_TITLE,
      };
    case "none":
      return { className: "ep-status", label: "No endpoint configured", title: DEFAULT_TITLE };
    case "ok": {
      const { profile: p, models } = status;
      const loaded = models.filter((m) => m.loaded);
      const tail = loaded.length
        ? `${count(loaded.length, "model")} loaded`
        : count(models.length, "model");
      return {
        className: "ep-status ok",
        label: `${p.name} · ${shortUrl(p.base_url)} · ${tail}`,
        title: loaded.length ? loaded.map((m) => modelName(m.id)).join(", ") : DEFAULT_TITLE,
      };
    }
    case "error": {
      const { profile: p, message } = status;
      // A 401/403 means the server answered: it wants a key, it is not down.
      const auth = /HTTP 40[13]\b/.test(message);
      const tail = auth ? (p.has_key ? "key rejected" : "needs an API key") : "unreachable";
      return {
        className: "ep-status bad",
        label: `${p.name} · ${shortUrl(p.base_url)} · ${tail}`,
        title: auth
          ? "The server answered but refused the request. Add or update the key in Endpoints."
          : message,
      };
    }
  }
}

/** Query function: rejects only when the endpoint list can't be fetched (→ `unreachable`). */
export async function fetchEndpointStatus(
  api: Pick<Api, "endpoints" | "models">,
  lastUsed: () => string | null | undefined,
): Promise<EndpointStatus> {
  const { profiles } = await api.endpoints();
  const profile = pickProfile(profiles, lastUsed());
  if (!profile) return { kind: "none" };
  try {
    const { models } = await api.models(profile.name);
    return { kind: "ok", profile, models };
  } catch (e) {
    return { kind: "error", profile, message: e instanceof Error ? e.message : "" };
  }
}

/** The endpoint last chosen in the New run dialog (persisted by the New run dialog). */
export function lastUsedEndpoint(): string | undefined {
  try {
    return (JSON.parse(localStorage.getItem("mc-newrun") || "{}") as { endpoint?: string })
      .endpoint;
  } catch {
    return undefined;
  }
}

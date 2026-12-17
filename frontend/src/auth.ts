/** Browser-only OIDC authorization-code + PKCE session bootstrap. */

import { UserManager, WebStorageStateStore } from "oidc-client-ts";

export type BrowserSession =
  | { state: "disabled" }
  | { state: "authenticated"; accessToken: string; displayName: string }
  | { state: "redirecting" };

const authMode = import.meta.env.VITE_AUTH_MODE || "disabled";
let manager: UserManager | undefined;

function required(name: string, value: string | undefined): string {
  if (!value?.trim()) throw new Error(`${name} must be set when VITE_AUTH_MODE=oidc`);
  return value;
}

function oidcManager(): UserManager {
  if (manager) return manager;
  manager = new UserManager({
    authority: required("VITE_OIDC_AUTHORITY", import.meta.env.VITE_OIDC_AUTHORITY),
    client_id: required("VITE_OIDC_CLIENT_ID", import.meta.env.VITE_OIDC_CLIENT_ID),
    redirect_uri: `${window.location.origin}${window.location.pathname}`,
    response_type: "code",
    scope: import.meta.env.VITE_OIDC_SCOPE || "openid profile email",
    userStore: new WebStorageStateStore({ store: window.sessionStorage }),
  });
  return manager;
}

export async function startSession(): Promise<BrowserSession> {
  if (authMode === "disabled") return { state: "disabled" };
  if (authMode !== "oidc") throw new Error("VITE_AUTH_MODE must be disabled or oidc");

  const client = oidcManager();
  const parameters = new URLSearchParams(window.location.search);
  if (parameters.has("code") && parameters.has("state")) {
    await client.signinRedirectCallback();
    window.history.replaceState({}, document.title, window.location.pathname);
  }
  const user = await client.getUser();
  if (!user || user.expired) {
    await client.signinRedirect();
    return { state: "redirecting" };
  }
  const profileName = user.profile.name || user.profile.preferred_username || user.profile.sub;
  return { state: "authenticated", accessToken: user.access_token, displayName: profileName };
}

export async function endSession(): Promise<void> {
  if (authMode !== "oidc") return;
  const client = oidcManager();
  await client.removeUser();
  window.location.assign(window.location.origin);
}

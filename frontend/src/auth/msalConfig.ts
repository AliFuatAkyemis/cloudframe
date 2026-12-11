import {
  InteractionRequiredAuthError,
  PublicClientApplication,
} from '@azure/msal-browser';
import type { AccountInfo, Configuration } from '@azure/msal-browser';

const clientId = (import.meta.env.VITE_ENTRA_CLIENT_ID ?? '').trim();
const tenantId = (import.meta.env.VITE_ENTRA_TENANT_ID ?? '').trim();
const apiScope = (import.meta.env.VITE_ENTRA_API_SCOPE ?? '').trim();

export const isEntraConfigured = Boolean(clientId && tenantId);

const msalConfig: Configuration = {
  auth: {
    clientId: clientId || '00000000-0000-0000-0000-000000000000',
    authority: `https://login.microsoftonline.com/${tenantId || 'common'}`,
    redirectUri:
      typeof window !== 'undefined' ? window.location.origin : 'http://localhost:5173',
  },
  cache: {
    cacheLocation: 'sessionStorage',
  },
};

export const msalInstance = isEntraConfigured
  ? new PublicClientApplication(msalConfig)
  : null;

export const loginRequest = {
  scopes: apiScope
    ? ['openid', 'profile', 'email', apiScope]
    : ['openid', 'profile', 'email'],
};

export async function acquireAuthToken(
  account?: AccountInfo | null,
): Promise<string | null> {
  if (!msalInstance) {
    return null;
  }

  const targetAccount =
    account ?? msalInstance.getActiveAccount() ?? msalInstance.getAllAccounts()[0] ?? null;

  if (!targetAccount) {
    return null;
  }

  try {
    const result = await msalInstance.acquireTokenSilent({
      ...loginRequest,
      account: targetAccount,
    });
    return apiScope ? result.accessToken : result.idToken;
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError) {
      const result = await msalInstance.acquireTokenPopup({
        ...loginRequest,
        account: targetAccount,
      });
      return apiScope ? result.accessToken : result.idToken;
    }
    throw error;
  }
}

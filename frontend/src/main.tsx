import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { MsalProvider } from '@azure/msal-react';
import { isEntraConfigured, msalInstance } from './auth/msalConfig';
import { initAnalytics } from './utils/analytics';
import './index.css';
import App from './App';

initAnalytics();

async function bootstrap() {
  if (isEntraConfigured && msalInstance) {
    await msalInstance.initialize();
    await msalInstance.handleRedirectPromise();
    const accounts = msalInstance.getAllAccounts();
    if (accounts.length > 0 && !msalInstance.getActiveAccount()) {
      msalInstance.setActiveAccount(accounts[0]);
    }
  }

  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      {isEntraConfigured && msalInstance ? (
        <MsalProvider instance={msalInstance}>
          <App />
        </MsalProvider>
      ) : (
        <App />
      )}
    </StrictMode>,
  );
}

void bootstrap();

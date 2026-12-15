import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';
import Cookies from 'js-cookie';
import { COOKIE_KEYS, COOKIE_CONFIG } from '@/constants';

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL;

// Create public axios instance (no authentication)
export const publicApiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
  },
  withCredentials: false,
});

// Authenticated instance. The session is an HttpOnly cookie set by the API
// at sign-in; the browser sends it, page scripts never see it.
export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
  },
  withCredentials: true,
});

// Cookie attributes for the cached account cookie. `secure` whenever the
// console is served over https, `sameSite: "lax"`.
const isHttps = () =>
  typeof window !== 'undefined' && window.location.protocol === 'https:';

export const cookieAttributes = (expires: number) => ({
  expires,
  sameSite: 'lax' as const,
  secure: isHttps(),
});

export const ACCOUNT_SESSION_CHANGED = 'tyb:account-session-changed';

const LOGIN_PATH = '/login';
const STARTER_LOGIN_PATH = '/starter-portal/login';

// Called when the API says the session is over (401): drop the cached
// account and send the user to the login page, preserving where they were
// so they land back there after signing in.
const endSession = () => {
  clearTokens();
  clearAccount();
  if (typeof window === 'undefined') return;
  const { pathname, search } = window.location;
  // The starter portal has its own login page.
  const loginPath = pathname.startsWith('/starter-portal')
    ? STARTER_LOGIN_PATH
    : LOGIN_PATH;
  if (pathname === loginPath || pathname.startsWith(`${loginPath}/`)) return;
  const redirectTo = encodeURIComponent(`${pathname}${search}`);
  window.location.assign(`${loginPath}?redirectTo=${redirectTo}`);
};

const sanitizeData = (data: unknown) => {
  if (!data) return data;

  try {
    const cloned =
      typeof data === 'string'
        ? JSON.parse(data)
        : Array.isArray(data)
        ? [...data]
        : { ...(data as Record<string, unknown>) };

    if (cloned && typeof cloned === 'object') {
      const maskList = [
        'password',
        'confirmPassword',
        'newPassword',
        'confirmNewPassword',
      ];

      maskList.forEach((key) => {
        if (key in (cloned as Record<string, unknown>)) {
          (cloned as Record<string, unknown>)[key] = '***';
        }
      });
    }

    return cloned;
  } catch {
    return data;
  }
};

// Request interceptor: dev logging only (auth rides in the session cookie)
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    if (process.env.NODE_ENV !== 'production' && !config.url?.startsWith('/auth/')) {
      const method = (config.method || 'GET').toUpperCase();
      const url = `${config.baseURL ?? ''}${config.url ?? ''}`;

      console.log('[API Request]', {
        method,
        url,
        payload: sanitizeData(config.data),
      });
    }

    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor: Handle 401 errors and refresh token
apiClient.interceptors.response.use(
  (response) => {
    // if (process.env.NODE_ENV !== 'production') {
    //   const method = (response.config.method || 'GET').toUpperCase();
    //   const url = `${response.config.baseURL ?? ''}${response.config.url ?? ''}`;

    //   console.log('[API Response]', {
    //     method,
    //     url,
    //     status: response.status,
    //     data: sanitizeData(response.data),
    //   });
    // }

    return response;
  },
  async (error: AxiosError) => {

    if (process.env.NODE_ENV !== 'production' && !error.config?.url?.startsWith('/auth/')) {
      const method = (error.config?.method || 'GET').toUpperCase();
      const url = `${error.config?.baseURL ?? ''}${error.config?.url ?? ''}`;

      console.error('[API Error]', {
        method,
        url,
        status: error.response?.status,
        data: sanitizeData(error.response?.data ?? error.message),
      });
    }

    const responseData = error.response?.data as { status_code?: number } | undefined;
    const isLogin = (error.config?.url ?? '').includes('/auth/login');
    if ((error.response?.status === 401 || responseData?.status_code === 401) && !isLogin) {
      endSession();
    }

    return Promise.reject(error);
  }
);

export const setAccount = (account: unknown) => {
  if (!account) {
    Cookies.remove(COOKIE_KEYS.ACCOUNT);
    return;
  }

  Cookies.set(COOKIE_KEYS.ACCOUNT, JSON.stringify(account), cookieAttributes(COOKIE_CONFIG.ACCOUNT.expires));
};

export const getAccount = <T = unknown>() => {
  const rawAccount = Cookies.get(COOKIE_KEYS.ACCOUNT);

  if (!rawAccount) {
    return null;
  }

  try {
    return JSON.parse(rawAccount) as T;
  } catch (error) {
    console.error('[Auth] Failed to parse account cookie', error);
    Cookies.remove(COOKIE_KEYS.ACCOUNT);
    return null;
  }
};

export const notifyAccountSessionChanged = () => {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(ACCOUNT_SESSION_CHANGED));
  }
};

export const clearAccount = () => {
  Cookies.remove(COOKIE_KEYS.ACCOUNT);
  notifyAccountSessionChanged();
};

/** Removes the token cookies older versions of the console stored. */
export const clearTokens = () => {
  Cookies.remove('accessToken');
  Cookies.remove('refreshToken');
};

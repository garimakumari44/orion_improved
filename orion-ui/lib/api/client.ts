const API_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  "http://127.0.0.1:8000/api";

interface RequestOptions extends RequestInit {
  token?: boolean;
}

/**
 * Shared authenticated fetch.
 *
 * Adds the current access token to requests when available.
 * Preserves caller-supplied headers and RequestInit options.
 */
export async function authenticatedFetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
  token = true,
): Promise<Response> {
  const headers = new Headers(init.headers);

  if (token && typeof window !== "undefined") {
    const accessToken = localStorage.getItem(
      "orion_access_token",
    );

    if (accessToken) {
      headers.set(
        "Authorization",
        `Bearer ${accessToken}`,
      );
    }
  }

  return fetch(input, {
    ...init,
    headers,
  });
}

export async function apiClient<T>(
  endpoint: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    token = true,
    ...fetchOptions
  } = options;

  const headers = new Headers(
    fetchOptions.headers,
  );

  headers.set(
    "Content-Type",
    "application/json",
  );

  const response = await authenticatedFetch(
    `${API_URL}${endpoint}`,
    {
      ...fetchOptions,
      headers,
    },
    token,
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
      data.detail ||
      "Something went wrong",
    );
  }

  return data;
}
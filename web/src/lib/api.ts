// Thin client for the dashboard API. Session cookies are same-origin; every write echoes the
// session's CSRF token in the `X-CSRF-Token` header.

import { apiError } from './i18n/backend.js';
import type {
	CardConfig,
	ComponentLayout,
	ComponentPreview,
	DiscordImport,
	Links,
	Me,
	PreviewFormat,
	ProfileOverrides,
	Visibility
} from './types.js';

export class ApiError extends Error {
	readonly status: number;
	readonly code: string;

	constructor(status: number, code: string, message: string) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
		this.code = code;
	}
}

let csrfToken = '';

export function setCsrfToken(token: string): void {
	csrfToken = token;
}

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE';

interface RequestOptions {
	signal?: AbortSignal;
	accept?: string;
}

/** Turn any error body (Statuscord envelope or FastAPI's default) into an ApiError. */
export async function errorFromResponse(res: Response): Promise<ApiError> {
	let code = `http_${res.status}`;
	let message = res.statusText || `HTTP ${res.status}`;
	try {
		const body: unknown = await res.json();
		if (body && typeof body === 'object') {
			const err = (body as { error?: { code?: unknown; message?: unknown } }).error;
			const detail = (body as { detail?: unknown }).detail;
			if (err && typeof err === 'object') {
				if (typeof err.code === 'string') code = err.code;
				if (typeof err.message === 'string') message = err.message;
			} else if (typeof detail === 'string') {
				message = detail;
			} else if (Array.isArray(detail) && detail.length) {
				const first = detail[0] as { loc?: unknown[]; msg?: string };
				const where = Array.isArray(first.loc) ? first.loc.slice(1).join('.') : '';
				message = where ? `${where}: ${first.msg ?? 'invalid value'}` : (first.msg ?? message);
				code = 'invalid_request';
			}
		}
	} catch {
		// Not JSON: keep the status text.
	}
	return new ApiError(res.status, code, message);
}

async function send(method: Method, path: string, body?: unknown, opts: RequestOptions = {}): Promise<Response> {
	const headers: Record<string, string> = { Accept: opts.accept ?? 'application/json' };
	if (method !== 'GET') headers['X-CSRF-Token'] = csrfToken;
	if (body !== undefined) headers['Content-Type'] = 'application/json';
	let res: Response;
	try {
		res = await fetch(path, {
			method,
			headers,
			body: body === undefined ? undefined : JSON.stringify(body),
			credentials: 'same-origin',
			cache: 'no-store',
			signal: opts.signal
		});
	} catch (err) {
		if (err instanceof DOMException && err.name === 'AbortError') throw err;
		throw new ApiError(0, 'network_error', 'Network error');
	}
	if (!res.ok) throw await errorFromResponse(res);
	return res;
}

async function json<T>(method: Method, path: string, body?: unknown, opts?: RequestOptions): Promise<T> {
	const res = await send(method, path, body, opts);
	const text = await res.text();
	if (!text) return undefined as T;
	const parsed = JSON.parse(text) as { success?: boolean; data?: T; error?: { code: string; message: string } };
	if (parsed.success === false) {
		throw new ApiError(res.status, parsed.error?.code ?? 'error', parsed.error?.message ?? 'Request failed');
	}
	return parsed.data as T;
}

export interface PreviewRequest {
	card: CardConfig;
	visibility: Visibility;
	profile: ProfileOverrides;
	format: PreviewFormat;
}

export const api = {
	me: () => json<Me>('GET', '/api/me'),
	setPublication: (pub: boolean, acknowledge: boolean) =>
		json<void>('PUT', '/api/me/publication', { public: pub, acknowledge }),
	putVisibility: (v: Visibility) => json<Visibility>('PUT', '/api/me/visibility', v),
	putProfile: (p: ProfileOverrides) => json<ProfileOverrides>('PUT', '/api/me/profile', p),
	putImport: (value: DiscordImport) => json<DiscordImport>('PUT', '/api/me/profile-import', value),
	deleteImport: () => json<void>('DELETE', '/api/me/profile-import'),
	putLayout: (value: ComponentLayout) => json<ComponentLayout>('PUT', '/api/me/component-layout', value),
	componentPreview: (value: unknown, signal?: AbortSignal) =>
		json<ComponentPreview>('POST', '/api/me/component-preview', value, { signal }),
	putCard: (c: CardConfig) => json<CardConfig>('PUT', '/api/me/card', c),
	putSlug: (slug: string | null) =>
		json<{ slug: string | null; links: Links }>('PUT', '/api/me/slug', { slug }),
	createApiKey: () => json<{ key: string; note?: string }>('POST', '/api/me/api-key'),
	deleteApiKey: () => json<void>('DELETE', '/api/me/api-key'),
	deleteMe: () => json<void>('DELETE', '/api/me'),
	logout: () => json<void>('POST', '/auth/logout'),
	/** Returns the rendered card as text (HTML document or SVG markup). */
	preview: async (req: PreviewRequest, signal?: AbortSignal, lang?: string): Promise<string> => {
		const accept = req.format === 'svg' ? 'image/svg+xml' : 'text/html';
		const path = '/api/me/preview' + (lang ? '?lang=' + encodeURIComponent(lang) : '');
		const res = await send('POST', path, req, { signal, accept });
		return res.text();
	}
};

/** A short, user-facing description of an error. */
export function describeError(err: unknown, messages: { network: string; rateLimited: string; forbidden: string }): string {
	if (err instanceof ApiError) {
		if (err.status === 0) return messages.network;
		if (err.status === 429) return messages.rateLimited;
		if (err.code === 'invalid_csrf') return messages.forbidden;
		return apiError(err.code, err.message);
	}
	if (err instanceof Error) return err.message;
	return String(err);
}

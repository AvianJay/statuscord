// Shared session state for the dashboard and the Card Studio.

import { api, ApiError, describeError, setCsrfToken } from './api.js';
import { t } from './i18n/index.js';
import type { Me } from './types.js';

type Status = 'loading' | 'anonymous' | 'ready' | 'error';

export const session = $state<{
	status: Status;
	me: Me | null;
	error: string | null;
	notice: string | null;
}>({ status: 'loading', me: null, error: null, notice: null });

let inflight: Promise<void> | null = null;

export function loadSession(force = false): Promise<void> {
	if (inflight && !force) return inflight;
	if (!force && session.status === 'ready') return Promise.resolve();
	inflight = (async () => {
		if (session.status !== 'ready') session.status = 'loading';
		try {
			const me = await api.me();
			setCsrfToken(me.csrf_token);
			session.me = me;
			session.status = 'ready';
			session.error = null;
		} catch (err) {
			if (err instanceof ApiError && err.status === 401) {
				endSession(null);
			} else {
				session.status = 'error';
				session.error = describeError(err, {
					network: t.common.networkError,
					rateLimited: t.errors.rateLimited,
					forbidden: t.errors.forbidden
				});
			}
		} finally {
			inflight = null;
		}
	})();
	return inflight;
}

/** Forget the local session (after logout, deletion or an expired cookie). */
export function endSession(notice: string | null): void {
	session.me = null;
	session.status = 'anonymous';
	session.notice = notice;
	setCsrfToken('');
}

/** Errors from writes: a 401 means the cookie expired, so drop back to the login screen. */
export function handleWriteError(err: unknown): string {
	if (err instanceof ApiError && err.status === 401) {
		endSession(t.errors.sessionExpired);
	}
	return describeError(err, {
		network: t.common.networkError,
		rateLimited: t.errors.rateLimited,
		forbidden: t.errors.forbidden
	});
}

export function loginHref(next: string, join = false): string {
	const params = new URLSearchParams();
	if (join) params.set('join', '1');
	params.set('next', next);
	return `/auth/login?${params.toString()}`;
}

/** Deep copy of plain JSON data (works on Svelte state proxies too). */
export function clone<T>(value: T): T {
	return JSON.parse(JSON.stringify(value)) as T;
}

export function same(a: unknown, b: unknown): boolean {
	return JSON.stringify(a) === JSON.stringify(b);
}

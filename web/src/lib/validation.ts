// Client-side mirrors of the server's validation rules (src/statuscord/models/settings.py).
// The server validates again; these only give faster, clearer feedback.

import type { ProfileLink, ProfileOverrides } from './types.js';

export const LIMITS = {
	displayName: 32,
	bio: 400,
	pronouns: 40,
	links: 8,
	linkLabel: 32,
	linkUrl: 512,
	declaredBadges: 24,
	hiddenList: 100,
	hiddenName: 128,
	slugMin: 2,
	slugMax: 32
} as const;

const SLUG_RE = /^[a-z0-9][a-z0-9._-]{0,30}[a-z0-9]$/;

export const RESERVED_SLUGS = new Set([
	'api', 'app', 'admin', 'auth', 'badge', 'card', 'dashboard', 'docs', 'embed', 'help',
	'login', 'logout', 'me', 'privacy', 'settings', 'static', 'studio', 'support', 'terms',
	'u', 'user', 'users', 'v1', 'widget', 'socket', 'discord', 'statuscord', 'official'
]);

export type SlugProblem = 'invalid' | 'reserved' | 'numeric';

export function normalizeSlug(value: string): string {
	return value.trim().toLowerCase();
}

export function slugProblem(value: string): SlugProblem | null {
	const slug = normalizeSlug(value);
	if (!SLUG_RE.test(slug)) return 'invalid';
	if (/^\d+$/.test(slug)) return 'numeric';
	if (RESERVED_SLUGS.has(slug)) return 'reserved';
	return null;
}

export function isValidLinkUrl(value: string): boolean {
	const url = value.trim();
	if (!url.toLowerCase().startsWith('https://') || url.length > LIMITS.linkUrl) return false;
	if (/["'<> \t\r\n]/.test(url)) return false;
	try {
		const parsed = new URL(url);
		return parsed.hostname.length > 0;
	} catch {
		return false;
	}
}

export function isValidLinkLabel(value: string): boolean {
	const n = [...value].length;
	return n >= 1 && n <= LIMITS.linkLabel;
}

/** Discord application IDs (snowflakes) are digit strings. */
export function isApplicationId(value: string): boolean {
	return /^\d{1,20}$/.test(value.trim());
}

/** Character count as Python counts it (code points), so limits match the server. */
export function charCount(value: string | null | undefined): number {
	return value ? [...value].length : 0;
}

export interface ProfileErrors {
	display_name?: boolean;
	bio?: boolean;
	pronouns?: boolean;
	links: { label: boolean; url: boolean }[];
}

export function profileErrors(p: ProfileOverrides): ProfileErrors {
	const errors: ProfileErrors = { links: [] };
	if (charCount(p.display_name) > LIMITS.displayName) errors.display_name = true;
	if (charCount(p.bio) > LIMITS.bio) errors.bio = true;
	if (charCount(p.pronouns) > LIMITS.pronouns) errors.pronouns = true;
	errors.links = p.links.map((l: ProfileLink) => ({
		label: !isValidLinkLabel(l.label),
		url: !isValidLinkUrl(l.url)
	}));
	return errors;
}

export function hasProfileErrors(e: ProfileErrors): boolean {
	return Boolean(e.display_name || e.bio || e.pronouns || e.links.some((l) => l.label || l.url));
}

/** Empty strings become null, links are trimmed: the shape the API expects. */
export function normalizeProfile(p: ProfileOverrides): ProfileOverrides {
	const text = (v: string | null) => {
		const s = (v ?? '').trim();
		return s ? s : null;
	};
	return {
		...p,
		display_name: text(p.display_name),
		bio: p.bio && p.bio.trim() ? p.bio.replace(/\s+$/, '') : null,
		pronouns: text(p.pronouns),
		links: p.links.map((l) => ({ label: l.label.trim(), url: l.url.trim() }))
	};
}

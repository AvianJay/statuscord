import { en, type Messages } from './en.js';
import { ja } from './ja.js';
import { zhTW } from './zhTW.js';

export const languages = { en: 'English', 'zh-TW': '繁體中文', ja: '日本語' } as const;
export type Locale = keyof typeof languages;
export const catalogs: Record<Locale, Messages> = { en, 'zh-TW': zhTW, ja };

export function supported(value: string | null | undefined): Locale | undefined {
	const tag = value?.trim().toLowerCase().replaceAll('_', '-');
	if (!tag || !/^(en|zh|ja)(-[a-z0-9]{1,8})*$/.test(tag)) return;
	if (tag.startsWith('zh')) return 'zh-TW';
	return tag.startsWith('ja') ? 'ja' : 'en';
}

export function pickLocale(preferences: readonly (string | null | undefined)[]): Locale {
	for (const candidate of preferences) {
		const match = supported(candidate);
		if (match) return match;
	}
	return 'en';
}

function initialLanguage(): Locale {
	if (typeof document === 'undefined') return 'en';
	let cookie: string | undefined;
	try {
		cookie = document.cookie.match(/(?:^|;\s*)statuscord_lang=([^;]*)/)?.[1];
	} catch {
		// Third-party or private browsing may block storage.
	}
	return pickLocale([new URL(location.href).searchParams.get('lang'), cookie,
		...(navigator.languages ?? []), navigator.language]);
}

// Client-only SPA. Mutate the catalog in place so draft forms, focus and API key displays
// survive language changes; never put form data in local storage or a preference cookie.
export const language = $state({ current: initialLanguage() });
export const t: Messages = $state({ ...catalogs[language.current] });
if (typeof document !== 'undefined') document.documentElement.lang = language.current;

export function selectLanguage(value: string): void {
	const next = supported(value);
	if (!next) return;
	language.current = next;
	Object.assign(t, catalogs[next]);
	if (typeof document === 'undefined') return;
	document.documentElement.lang = next;
	try {
		const secure = location.protocol === 'https:' ? '; Secure' : '';
		document.cookie = `statuscord_lang=${next}; Path=/; Max-Age=31536000; SameSite=Lax${secure}`;
	} catch {
		// Keep the in-memory selection even when persistence isn't available.
	}
}

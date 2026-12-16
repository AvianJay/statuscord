import { en, type Messages } from './en.js';

// Add translations here (for example `'zh-TW': zhTW`) with the same shape as `en`.
const catalogs: Record<string, Messages> = { en };

function pickLocale(): string {
	if (typeof navigator === 'undefined') return 'en';
	for (const lang of navigator.languages ?? [navigator.language]) {
		if (lang in catalogs) return lang;
		const base = lang.split('-')[0];
		if (base in catalogs) return base;
	}
	return 'en';
}

export const locale = pickLocale();

/** The active message catalog. */
export const t: Messages = catalogs[locale] ?? en;

/** Fill `{name}` placeholders. Unknown placeholders are left as they are. */
export function fmt(template: string, vars: Record<string, string | number>): string {
	return template.replace(/\{(\w+)\}/g, (whole, key: string) =>
		key in vars ? String(vars[key]) : whole
	);
}

export function formatDate(iso: string | null | undefined): string {
	if (!iso) return '';
	const date = new Date(iso);
	if (Number.isNaN(date.getTime())) return iso;
	return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

// Colour helpers. The API stores profile colours as integers 0..0xFFFFFF.

export const COLOR_MAX = 0xffffff;

const HEX6 = /^#?([0-9a-f]{6})$/i;
const HEX3 = /^#?([0-9a-f]{3})$/i;

export function isHexColor(value: string): boolean {
	return HEX6.test(value.trim()) || HEX3.test(value.trim());
}

/** `#rrggbb` (lowercase) for an integer colour, or `fallback` when unset/invalid. */
export function intToHex(value: number | null | undefined, fallback = '#000000'): string {
	if (value == null || !Number.isInteger(value) || value < 0 || value > COLOR_MAX) return fallback;
	return `#${value.toString(16).padStart(6, '0')}`;
}

/** Parse `#rgb` / `#rrggbb` (with or without `#`). Returns null for anything else. */
export function hexToInt(value: string): number | null {
	const v = value.trim();
	const six = HEX6.exec(v);
	if (six) return parseInt(six[1], 16);
	const three = HEX3.exec(v);
	if (three) {
		const [r, g, b] = three[1];
		return parseInt(`${r}${r}${g}${g}${b}${b}`, 16);
	}
	return null;
}

/** Normalise a hex colour for `<input type="color">` (needs `#rrggbb`), or null. */
export function toColorInputValue(value: string): string | null {
	const n = hexToInt(value);
	return n == null ? null : intToHex(n);
}

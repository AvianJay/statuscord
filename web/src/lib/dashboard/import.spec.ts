import { describe, expect, it } from 'vitest';
import { available, reviewImport, selected } from './import.js';

const user = '94490510688792576';
const profile = { version: 1, user_id: user, pronouns: 'they', badges: [{ id: 'future', rarity: 1 }] };

describe('private profile review', () => {
	it('sends only explicitly selected fields', () => {
		const input = reviewImport(JSON.stringify(profile), user);
		expect(available(input)).toEqual(['pronouns', 'badges']);
		expect(selected(input, [])).toEqual({ version: 1, user_id: user });
		expect(selected(input, ['badges'])).toEqual({ ...profile, pronouns: undefined });
		expect(() => reviewImport(JSON.stringify(profile), '123')).toThrow();
	});
	it.each([{token: 'secret'}, {version: 3}, {badges: [{id: 'x', cookie: 'secret'}]},
		{bio: 'Bearer secret'}, {pronouns: 'a'.repeat(100000)}, {links: [{url:'x', headers:{}}]}])(
		'rejects unsafe or unsupported input locally', (bad) => {
			expect(() => reviewImport(JSON.stringify({...profile, ...bad}), user)).toThrow();
		}
	);
});

import { describe, expect, it } from 'vitest';
import { available, reviewImport, selected } from './import.js';

const user = '94490510688792576';
const profile = { version: 1, user_id: user, pronouns: 'they', badges: [{ id: 'future', rarity: 1 }] };

describe('private profile review', () => {
	it('separates nested profile fields, individual connections and private catalog data', () => {
		const data = {
			version: 2, profile: { id: user, bio: 'hi\n**there**', avatar: 'a'.repeat(32), pronouns: 'they' },
			connections: [{ type: 'github', name: 'one' }, { type: 'steam', name: 'two' }],
			profile_frame: { id: '123', sku_id: '234' }, badge_directory: { catalog: [{ id: 'unearned' }] }
		};
		const reviewed = reviewImport(JSON.stringify(data), user);
		expect(selected(reviewed, ['bio', 'connections', 'profile_frame'], ['connections:1'])).toEqual({
			version: 2, user_id: user, profile: { id: user, bio: data.profile.bio },
			connections: [data.connections[0]], profile_frame: data.profile_frame
		});
		expect(available(reviewed)).not.toContain('badges');
		for (const invalid of [
			{ user_id: '123' }, { profile: { id: '123' }, user_id: user }, { bio: 'v1 only' },
			{ profile_effect: { id: '5', effects: [{ src: 'https://example.org/icon.png' }] } },
			{ badge_directory: { catalog: [{ id: 'a', milestones: [{ token: 'bad' }] }] } },
			{ assets: [{ type: 'avatar', url: 'https://cdn.discordapp.com/avatars/../bad' }] }
		]) expect(() => reviewImport(JSON.stringify({ ...data, ...invalid }), user)).toThrow();
	});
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

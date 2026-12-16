import { describe, expect, it, vi } from 'vitest';
// @ts-expect-error -- browser tsconfig intentionally omits Node types; this fixture runs only in Vitest
import { runInNewContext } from 'node:vm';
import { reviewImport } from './import.js';
import source from './self-export.js.txt?raw';

const user = '94490510688792576';
const script = source.replace('__STATUSCORD_USER_ID__', user);
function run(common: object, copy: (value: string) => void) {
	return runInNewContext(script, { location: { origin: 'https://discord.com' },
		Vencord: { Webpack: { Common: common } }, copy, TextEncoder, URL });
}

describe('self-export script on synthetic client APIs', () => {
	it('reads only the two fixed current-account routes and ignores unrelated secrets', async () => {
		const copy = vi.fn();
		const canary = 'do-not-share-this';
		const get = vi.fn()
			.mockResolvedValueOnce({body: {
				user: { id: user, email: canary, collectibles: { new_kind: { id: '23', private: canary } } },
				user_profile: { bio: 'hello', theme_colors: [0,1], links: [
					{ label: 'Website', url: 'https://example.org' }, { label: 'Bad', url: 'https://test.org/?code=' + canary }
				] },
				connected_accounts: [
					{ type: 'example', name: 'public', visibility: 1, metadata: {key: canary} },
					{ type: 'example', name: canary }, { type: 'example', name: canary, visibility: 0 },
					{ type: 'example', name: canary, visibility: 1, revoked: true }
				],
				badges: [{ id: 'quest', description: 'A quest', token: canary }],
				session_id: canary, premium_since: '2026-07-01'
			}})
			.mockResolvedValueOnce({body: { badges: [
				{ id: 'quest', level: 2 }, { badge: { id:'future', rarity: 0.25 }, unlocked_at: '2026-01-02' },
				{ id:'locked', unlocked: false }, { badge: { id:'locked-nested', owned: false } },
				{ user_id:'another', id:'other-account' }
			] }});
		const result = await run({
			UserStore: { getCurrentUser: () => ({id: user, get token() { throw Error('must not access'); }}) },
			UserProfileStore: { getUserProfile: () => ({ pronouns: 'they' }) },
			RestAPI: { get }
		}, copy);
		expect(get.mock.calls).toEqual([[{url: '/users/' + user + '/profile', retries: 0}], [{url: '/users/@me/badges', retries: 0}]]);
		expect(copy).toHaveBeenCalledOnce();
		expect(copy.mock.calls[0][0]).not.toContain(canary);
		expect(String(result)).not.toContain('hello');
		const exported = reviewImport(copy.mock.calls[0][0], user);
		expect(exported.badges).toEqual([{id:'quest',description:'A quest',tier:2},
			{id:'future',rarity:0.25,unlocked_at:'2026-01-02'}]);
		expect(exported.connected_accounts).toEqual([{type:'example',name:'public'}]);
		expect(exported.cosmetics).toEqual([{type:'new_kind',id:'23'}]);
		expect(exported.nitro).toEqual({since:'2026-07-01'});
	});
	it('uses cached fields when the named HTTP client is unavailable', async () => {
		const copy = vi.fn();
		await run({ UserStore: { getCurrentUser: () => ({id: user}) },
			UserProfileStore: { getUserProfile: () => ({ bio:'mine', userId: user }) } }, copy);
		expect(reviewImport(copy.mock.calls[0][0], user)).toEqual({version:1,user_id:user,bio:'mine'});
	});
	it('fails closed on account change and credential-shaped profile text', async () => {
		const copy = vi.fn();
		const get = vi.fn();
		await expect(run({UserStore:{getCurrentUser:() => ({id:'another'})}, RestAPI:{get}}, copy)).rejects.toThrow();
		expect(get).not.toHaveBeenCalled();
		const account = {id: user};
		await expect(run({ UserStore:{getCurrentUser:() => account},
			RestAPI:{get:async () => { account.id = 'another'; return {body:{}}; }} },copy)).rejects.toThrow();
		await expect(run({ UserStore:{getCurrentUser:() => ({id:user})},
			UserProfileStore:{getUserProfile:() => ({ bio:'Bearer private-canary' })} },copy)).rejects.toThrow();
		expect(copy).not.toHaveBeenCalled();
	});
});

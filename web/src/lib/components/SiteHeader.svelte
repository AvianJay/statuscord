<script lang="ts">
	import { page } from '$app/state';
	import { session } from '#lib/session.svelte.js';
	import { replaceState } from '$app/navigation';
	import { fmt, language, languages, selectLanguage, t } from '#lib/i18n/index.js';
	import Mark from './Mark.svelte';

	const links = $derived([
		{ href: '/dashboard', label: t.nav.dashboard },
		{ href: '/studio', label: t.nav.studio }
	]);

	function chooseLanguage(value: string) {
		selectLanguage(value);
		if (page.url.searchParams.has('lang')) {
			const url = new URL(page.url.href);
			url.searchParams.set('lang', language.current);
			replaceState(url, page.state);
		}
	}

	function current(href: string): boolean {
		const path = page.url.pathname;
		return path === href || path.startsWith(`${href}/`);
	}
</script>

<header class="site-header">
	<div class="inner">
		<a class="brand" href="/" data-sveltekit-reload aria-label={t.nav.home}>
			<Mark />
			<span>{t.brand.name}</span>
		</a>
		<nav aria-label={t.nav.label}>
			<ul>
				{#each links as link (link.href)}
					<li>
						<a href={link.href} aria-current={current(link.href) ? 'page' : undefined}>{link.label}</a>
					</li>
				{/each}
			</ul>
		</nav>
		<select class="language" aria-label={t.nav.language} value={language.current}
			onchange={(e) => chooseLanguage(e.currentTarget.value)}>
			{#each Object.entries(languages) as [code, name]}
				<option value={code} lang={code}>{name}</option>
			{/each}
		</select>
		{#if session.me}
			<div class="who" title={fmt(t.nav.signedInAs, { name: session.me.user.username })}>
				{#if session.me.user.avatar_url}
					<img src={session.me.user.avatar_url} alt="" width="32" height="32" referrerpolicy="no-referrer" />
				{/if}
				<span class="visually-hidden">{fmt(t.nav.signedInAs, { name: session.me.user.username })}</span>
				<span class="who-name" aria-hidden="true">{session.me.user.display_name}</span>
			</div>
		{/if}
	</div>
</header>

<style>
	.site-header {
		position: sticky;
		top: 0;
		z-index: 20;
		background: rgb(13 26 31 / 0.92);
		backdrop-filter: blur(10px);
		border-bottom: 1px solid var(--line);
		padding-top: env(safe-area-inset-top);
	}
	.inner {
		width: min(100% - 2rem, 72rem);
		margin-inline: auto;
		display: flex;
		align-items: center;
		gap: 0.75rem;
		min-height: 3.75rem;
	}
	.brand {
		display: inline-flex;
		align-items: center;
		gap: 0.55rem;
		color: var(--text);
		text-decoration: none;
		font-weight: 800;
		font-size: 1.125rem;
		letter-spacing: -0.015em;
		margin-right: auto;
	}
	nav ul {
		display: flex;
		gap: 0.25rem;
		list-style: none;
		margin: 0;
		padding: 0;
	}
	nav a {
		display: inline-flex;
		align-items: center;
		min-height: 2.5rem;
		padding: 0.3rem 0.7rem;
		border-radius: var(--r-m);
		color: var(--muted);
		text-decoration: none;
		font-weight: 650;
		white-space: nowrap;
	}
	nav a:hover {
		color: var(--text);
		background: var(--raised);
	}
	nav a[aria-current='page'] {
		color: var(--text);
		box-shadow: inset 0 -2px 0 var(--signal);
		border-radius: var(--r-m) var(--r-m) 2px 2px;
	}
	.language {
		appearance: auto;
		background-image: none;
		font-size: var(--fs-small);
		padding: 0.4rem;
		width: auto;
		flex-shrink: 0;
		min-height: 2.25rem;
	}
	.who {
		display: inline-flex;
		align-items: center;
		gap: 0.5rem;
		padding-left: 0.5rem;
	}
	.who img {
		width: 2rem;
		height: 2rem;
		border-radius: 50%;
		background: var(--raised);
	}
	.who-name {
		color: var(--muted);
		font-size: var(--fs-small);
		max-width: 10rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	@media (max-width: 46rem) {
		.who-name {
			display: none;
		}
		.brand span {
			display: none;
		}
		.brand {
			margin-right: 0;
		}
		nav {
			margin-right: auto;
		}
	}
	@media (max-width: 30rem) {
		.inner { width: calc(100% - 1rem); gap: 0.25rem; }
		nav a { font-size: 0.85rem; padding-inline: 0.3rem; }
		.language { font-size: 0.8rem; padding-inline: 0.2rem; }
		.who { position: absolute; padding-left: 0; }
		.who img { display: none; }
	}
	@media (max-width: 23rem) {
		nav a { font-size: 0.75rem; padding-inline: 0.15rem; }
		.language { font-size: 0.75rem; }
	}
</style>

<script lang="ts">
	import '@fontsource-variable/atkinson-hyperlegible-next';
	import '@fontsource-variable/atkinson-hyperlegible-mono';
	import '../app.css';
	import favicon from '#lib/assets/favicon.svg';
	import SiteHeader from '#lib/components/SiteHeader.svelte';
	import SiteFooter from '#lib/components/SiteFooter.svelte';
	import { loadSession } from '#lib/session.svelte.js';
	import { t } from '#lib/i18n/index.js';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	loadSession();
</script>

<svelte:head>
	<link rel="icon" href={favicon} type="image/svg+xml" />
</svelte:head>

<a class="skip-link" href="#main">{t.nav.skip}</a>
<div class="shell">
	<SiteHeader />
	<main id="main" tabindex="-1">
		{@render children()}
	</main>
	<SiteFooter />
</div>

<style>
	.shell {
		min-height: 100vh;
		min-height: 100dvh;
		display: grid;
		grid-template-rows: auto 1fr auto;
	}
	main:focus {
		outline: none;
	}
	.skip-link {
		position: absolute;
		left: 1rem;
		top: -4rem;
		z-index: 50;
		padding: 0.6rem 1rem;
		border-radius: var(--r-m);
		background: var(--signal);
		color: var(--signal-ink);
		font-weight: 700;
	}
	.skip-link:focus {
		top: 0.75rem;
	}
</style>

<script lang="ts">
	import { page } from '$app/state';
	import { fmt, t } from '#lib/i18n/index.js';
	import { loadSession, session } from '#lib/session.svelte.js';
	import LoginPanel from '#lib/components/LoginPanel.svelte';
	import PublicationSection from '#lib/dashboard/PublicationSection.svelte';
	import VisibilitySection from '#lib/dashboard/VisibilitySection.svelte';
	import ProfileImporter from '#lib/dashboard/ProfileImporter.svelte';
	import ComponentBuilder from '#lib/dashboard/ComponentBuilder.svelte';
	import ProfileSection from '#lib/dashboard/ProfileSection.svelte';
	import SlugSection from '#lib/dashboard/SlugSection.svelte';
	import IntegrationsSection from '#lib/dashboard/IntegrationsSection.svelte';
	import ApiKeySection from '#lib/dashboard/ApiKeySection.svelte';
	import DataSection from '#lib/dashboard/DataSection.svelte';

	const sections = $derived([
		['publication', t.dashboard.sections.publication],
		['visibility', t.dashboard.sections.visibility],
		['profile', t.dashboard.sections.profile],
		['import', t.importer.title],
		['builder', t.builder.title],
		['slug', t.dashboard.sections.slug],
		['integrations', t.dashboard.sections.integrations],
		['api-key', t.dashboard.sections.apiKey],
		['data', t.dashboard.sections.data]
	] as const);

	// `?joined=1|0` is added by the OAuth callback after "Add me to the server".
	const joined = page.url.searchParams.get('joined');
	let dismissed = $state(false);
	const joinNotice = $derived(joined === '1' ? t.notices.joined : joined === '0' ? t.notices.joinFailed : '');
</script>

<svelte:head>
	<title>{t.meta.dashboardTitle}</title>
</svelte:head>

{#if session.status === 'loading'}
	<div class="page"><p class="loading" role="status">{t.common.loading}</p></div>
{:else if session.status === 'error'}
	<div class="page">
		<div class="callout danger" role="alert">
			<strong>{t.errors.loadFailed}</strong>
			<p>{session.error}</p>
			<div><button type="button" class="btn" onclick={() => loadSession(true)}>{t.common.retry}</button></div>
		</div>
	</div>
{:else if session.status === 'anonymous' || !session.me}
	<div class="page"><LoginPanel next="/dashboard" /></div>
{:else}
	{@const me = session.me}
	<div class="page dashboard">
		<nav class="toc" aria-label={t.nav.sections}>
			<p class="toc-title">{t.nav.sections}</p>
			<ul>
				{#each sections as [id, label] (id)}
					<li>
						<a href="#{id}">
							{#if id === 'publication'}<span class="pub-dot" class:on={me.public} aria-hidden="true"></span>{/if}
							{label}
						</a>
					</li>
				{/each}
			</ul>
		</nav>

		<div class="content">
			<header class="intro">
				<h1>{t.dashboard.heading}</h1>
				<p class="muted">{fmt(t.dashboard.greeting, { name: me.user.display_name })}</p>
			</header>

			{#if !dismissed && joinNotice}
				<div class="callout {joined === '1' ? 'ok' : 'warn'} notice" role="status">
					<p>{joinNotice}</p>
					<button type="button" class="btn btn-quiet btn-small" onclick={() => (dismissed = true)}>{t.notices.dismiss}</button>
				</div>
			{/if}

			<PublicationSection {me} />
			<VisibilitySection {me} />
			<ProfileSection {me} />
			<ProfileImporter {me} />
			<ComponentBuilder {me} />
			<SlugSection {me} />
			<IntegrationsSection {me} />
			<ApiKeySection {me} />
			<DataSection />
		</div>
	</div>
{/if}

<style>
	.loading {
		color: var(--muted);
		padding-block: 3rem;
	}
	.dashboard {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		gap: 0 3rem;
		padding-top: 0;
	}
	@media (min-width: 64rem) {
		.dashboard {
			grid-template-columns: 11rem minmax(0, 1fr);
			padding-top: 1.5rem;
		}
	}
	.content {
		min-width: 0;
		grid-template-columns: minmax(0, 1fr);
		max-width: 58rem;
		display: grid;
		gap: 0;
	}
	.intro {
		display: grid;
		gap: 0.25rem;
		padding-block: 1.5rem 1.25rem;
	}
	@media (min-width: 64rem) {
		.intro {
			padding-top: 0;
		}
	}
	.notice {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 1.25rem;
	}
	.content > :global(.publication) {
		margin-bottom: 1.5rem;
	}
	.content > :global(.block:first-of-type) {
		border-top: 1px solid var(--line);
		padding-top: 2.25rem;
	}

	/* Section index: a sticky sidebar on wide screens, a sticky scrolling strip on phones. */
	.toc {
		position: sticky;
		top: calc(3.75rem + env(safe-area-inset-top));
		z-index: 10;
		margin-inline: -1rem;
		padding: 0.4rem 1rem;
		background: rgb(13 26 31 / 0.94);
		backdrop-filter: blur(8px);
		border-bottom: 1px solid var(--line);
	}
	.toc-title {
		display: none;
	}
	.toc ul {
		display: flex;
		gap: 0.25rem;
		margin: 0;
		padding: 0;
		list-style: none;
		overflow-x: auto;
		scrollbar-width: none;
	}
	.toc a {
		display: inline-flex;
		align-items: center;
		gap: 0.45rem;
		min-height: 2.5rem;
		padding: 0.25rem 0.7rem;
		border-radius: var(--r-m);
		color: var(--muted);
		text-decoration: none;
		white-space: nowrap;
		font-size: var(--fs-small);
		font-weight: 650;
	}
	.toc a:hover {
		color: var(--text);
		background: var(--raised);
	}
	.pub-dot {
		width: 0.55rem;
		height: 0.55rem;
		border-radius: 50%;
		background: var(--faint);
	}
	.pub-dot.on {
		background: var(--signal);
		box-shadow: 0 0 6px var(--signal);
	}
	@media (min-width: 64rem) {
		.toc {
			top: calc(3.75rem + 1.5rem);
			align-self: start;
			margin: 0;
			padding: 0;
			background: none;
			backdrop-filter: none;
			border: 0;
		}
		.toc-title {
			display: block;
			margin-bottom: 0.5rem;
			color: var(--faint);
			font-size: var(--fs-small);
			font-weight: 650;
		}
		.toc ul {
			flex-direction: column;
			overflow: visible;
			border-left: 1px solid var(--line);
		}
		.toc a {
			border-radius: 0 var(--r-m) var(--r-m) 0;
			margin-left: -1px;
			border-left: 2px solid transparent;
			font-size: var(--fs-body);
			font-weight: 500;
		}
		.toc a:hover {
			border-left-color: var(--line-strong);
		}
	}
</style>

<script lang="ts">
	import { untrack } from 'svelte';
	import { api } from '#lib/api.js';
	import { exportCardJson, parseCardImport, tokensForTheme } from '#lib/card.js';
	import { downloadText } from '#lib/clipboard.js';
	import { widgetName, widgetDescription } from '#lib/i18n/backend.js';
	import { fmt, t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { clone, loadSession, same, session } from '#lib/session.svelte.js';
	import LoginPanel from '#lib/components/LoginPanel.svelte';
	import SaveBar from '#lib/components/SaveBar.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import CardPreview from '#lib/studio/CardPreview.svelte';
	import ThemePicker from '#lib/studio/ThemePicker.svelte';
	import TokenEditor from '#lib/studio/TokenEditor.svelte';
	import WidgetArranger from '#lib/studio/WidgetArranger.svelte';
	import type { CardConfig, Me } from '#lib/types.js';

	const saver = new SaveState();
	let draft = $state<CardConfig | null>(null);
	/** Bumped to rebuild the widget list after discard/import. */
	let arrangement = $state(0);
	let notice = $state('');
	let fileInput: HTMLInputElement | undefined = $state();

	// Initialise the draft once the session is available.
	$effect(() => {
		const me = session.me;
		if (me && draft === null) untrack(() => (draft = clone(me.card)));
		if (!me) untrack(() => (draft = null));
	});

	let me = $derived(session.me);
	const widgets = $derived((me?.widgets_available ?? []).map(({ id, name, description }) => ({
		id, name: widgetName(id, name), description: widgetDescription(id, description)
	})));
	let theme = $derived(me && draft ? me.themes.find((th) => th.id === draft!.theme) : undefined);
	let dirty = $derived(Boolean(me && draft && !same(draft, me.card)));
	let transparentSupported = $derived(theme ? theme.supports_transparent : true);

	function selectTheme(current: Me, card: CardConfig, id: string) {
		const next = current.themes.find((th) => th.id === id);
		card.theme = id;
		const cleaned = tokensForTheme(card.tokens, next);
		card.tokens = cleaned.tokens;
		if (next && !next.supports_transparent) card.transparent = false;
		if (next && !next.layouts.includes(card.layout)) card.layout = next.layouts[0];
		notice = cleaned.dropped ? t.studio.tokensDropped : '';
	}

	async function save() {
		if (!draft) return;
		const body = clone(draft);
		await saver.run(async () => {
			const saved = await api.putCard(body);
			if (session.me) session.me.card = saved;
			draft = clone(saved);
			arrangement++;
		}, t.studio.saved);
	}

	function discard() {
		if (!me) return;
		draft = clone(me.card);
		arrangement++;
		notice = '';
		saver.reset();
	}

	function exportJson() {
		if (draft) downloadText(`statuscord-card-${draft.theme}.json`, exportCardJson(draft));
	}

	async function importJson(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		input.value = '';
		if (!file || !me) return;
		const text = file.size > 256 * 1024 ? '' : await file.text();
		const result = parseCardImport(text);
		if (!result.ok) {
			const e = t.studio.importErrors;
			const msg =
				result.error === 'json'
					? e.json
					: result.error === 'unknownKey'
						? fmt(e.unknownKey, { key: result.key ?? '' })
						: result.error === 'field'
							? fmt(e.field, { key: result.key ?? '' })
							: e.shape;
			saver.fail(msg);
			return;
		}
		draft = result.card;
		arrangement++;
		saver.reset();
		const known = me.themes.length === 0 || me.themes.some((th) => th.id === result.card.theme);
		notice = known ? t.studio.imported : fmt(t.studio.importUnknownTheme, { theme: result.card.theme });
	}
</script>

<svelte:head>
	<title>{t.meta.studioTitle}</title>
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
{:else if !me}
	<div class="page"><LoginPanel next="/studio" lead={t.landing.studioLead} /></div>
{:else if draft}
	<div class="page studio">
		<header class="intro">
			<h1>{t.studio.heading}</h1>
			<p class="muted">{t.studio.lead}</p>
		</header>

		<div class="layout">
			<section class="preview-col" aria-labelledby="preview-title">
				<h2 id="preview-title" class="visually-hidden">{t.studio.preview}</h2>
				<div class="sticky">
					<CardPreview card={draft} visibility={me.visibility} profile={me.profile} />
				</div>
			</section>

			<div class="controls">
				<section class="group" aria-labelledby="theme-title">
					<h2 id="theme-title">{t.studio.theme}</h2>
					{#if me.themes.length}
						<ThemePicker themes={me.themes} value={draft.theme} onselect={(id) => selectTheme(me, draft!, id)} />
						{#if theme && theme.layouts.length > 1}
							<label for="card-layout">{t.studio.layout}</label>
							<select id="card-layout" bind:value={draft.layout}>
								{#each theme.layouts as layout (layout)}
									<option value={layout}>
										{layout === 'compact' ? t.studio.compactLayout : t.studio.profileLayout}
									</option>
								{/each}
							</select>
						{/if}
					{:else}
						<p class="muted small">{t.studio.themeNone}</p>
					{/if}
				</section>

				{#if theme}
					<section class="group" aria-labelledby="tokens-title">
						<h2 id="tokens-title">{t.studio.tokens}</h2>
						<p class="muted small">{t.studio.tokensHelp}</p>
						<TokenEditor {theme} bind:tokens={draft.tokens} />
					</section>
				{/if}

				<section class="group" aria-labelledby="widgets-title">
					<h2 id="widgets-title">{t.studio.widgets}</h2>
					{#key arrangement}
						<WidgetArranger available={widgets} bind:widgets={draft.widgets} />
					{/key}
				</section>

				<section class="group options" aria-labelledby="options-title">
					<h2 id="options-title">{t.studio.options}</h2>
					<Switch
						label={t.studio.transparent}
						description={t.studio.transparentHelp}
						bind:checked={draft.transparent}
						disabled={!transparentSupported}
						note={transparentSupported ? '' : t.studio.transparentUnsupported}
					/>
					<Switch
						label={t.studio.adaptiveSpotify}
						description={t.studio.adaptiveSpotifyHelp}
						bind:checked={draft.adaptive_spotify}
					/>
				</section>

				<section class="group" aria-labelledby="io-title">
					<h2 id="io-title">{t.studio.importExport}</h2>
					<p class="muted small">{t.studio.importExportHelp}</p>
					<div class="actions">
						<button type="button" class="btn" onclick={exportJson}>{t.studio.export}</button>
						<button type="button" class="btn" onclick={() => fileInput?.click()}>{t.studio.import}</button>
						<input
							bind:this={fileInput}
							type="file"
							accept="application/json,.json"
							class="visually-hidden"
							tabindex="-1"
							aria-hidden="true"
							onchange={importJson}
						/>
					</div>
				</section>

				{#if notice}<p class="callout warn small" role="status">{notice}</p>{/if}

				<div class="savebar-wrap" class:active={dirty || !!saver.message}>
					<SaveBar {saver} {dirty} label={t.studio.save} onsave={save} ondiscard={discard} />
				</div>
			</div>
		</div>
	</div>
{/if}

<style>
	.loading {
		color: var(--muted);
		padding-block: 3rem;
	}
	.intro {
		display: grid;
		gap: 0.25rem;
		padding-block: 0.5rem 1.5rem;
	}
	.layout {
		display: grid;
		gap: 1.5rem;
	}
	@media (min-width: 60rem) {
		.layout {
			grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr);
			gap: 2.5rem;
			align-items: start;
		}
		.preview-col {
			order: 2;
		}
		.sticky {
			position: sticky;
			top: 5rem;
		}
	}
	.controls {
		display: grid;
		gap: 0;
		min-width: 0;
	}
	.group {
		display: grid;
		gap: 0.75rem;
		padding-block: 1.5rem;
		border-top: 1px solid var(--line);
	}
	.group:first-child {
		border-top: 0;
		padding-top: 0;
	}
	.group h2 {
		font-size: var(--fs-h3);
	}
	.options {
		gap: 0;
	}
	.options h2 {
		margin-bottom: 0.25rem;
	}
	.options > :global(.switch-row + .switch-row) {
		border-top: 1px solid var(--line);
	}
	.savebar-wrap {
		margin-inline: -1rem;
		padding: 0 1rem calc(0.75rem + env(safe-area-inset-bottom));
	}
	.savebar-wrap.active {
		position: sticky;
		bottom: 0;
		z-index: 5;
		background: var(--ground);
	}
	@media (min-width: 60rem) {
		.savebar-wrap {
			margin-inline: 0;
			padding-inline: 0;
		}
	}
</style>

<script lang="ts">
	import { untrack } from 'svelte';
	import { api } from '#lib/api.js';
	import { t } from '#lib/i18n/index.js';
	import { SaveState } from '#lib/saving.svelte.js';
	import { clone, handleWriteError, same, session } from '#lib/session.svelte.js';
	import { downloadText } from '#lib/clipboard.js';
	import ColorField from '#lib/components/ColorField.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import SaveBar from '#lib/components/SaveBar.svelte';
	import WidgetArranger from '#lib/studio/WidgetArranger.svelte';
	import Preview from './ComponentPreview.svelte';
	import type { Me, ComponentLayout, ComponentPreview } from '#lib/types.js';

	let { me }: { me: Me } = $props();
	const i = $derived(t.builder);
	const saver = new SaveState();
	const modules = $derived(Object.entries(i.modules).map(([id, name]) => ({ id, name, description: '' })));
	let draft = $state<ComponentLayout>(untrack(() => clone(me.component_layout)));
	let dirty = $derived(!same(draft, me.component_layout));
	let preview = $state<ComponentPreview | null>(null);
	let revision = $state(0);
	let refresh = $state(0);
	let error = $state('');
	let busy = $state(false);
	let upload = $state<HTMLInputElement>();

	// Send only the layout. Saved profile / visibility changes also trigger a fresh projection.
	let query = $derived(JSON.stringify([draft, me.public, me.visibility, me.profile, me.profile_import, me.component_layout, refresh]));
	$effect(() => {
		const [value] = JSON.parse(query) as [ComponentLayout];
		const abort = new AbortController();
		busy = true;
		error = '';
		let retries = 0;
		let timer = setTimeout(loadPreview, 350);
		async function loadPreview() {
			try {
				const result = await api.componentPreview(value, abort.signal);
				if (abort.signal.aborted) return;
				preview = result;
				if (result.pending_tag && retries < 3) {
					timer = setTimeout(loadPreview, 1500 * 2 ** retries++);
				}
			} catch (err) {
				if (!abort.signal.aborted) error = handleWriteError(err);
			} finally {
				if (!abort.signal.aborted) busy = false;
			}
		}
		return () => {
			clearTimeout(timer);
			abort.abort();
		};
	});

	function apply(value: ComponentLayout) {
		saver.reset();
		draft = clone(value);
		revision += 1;
	}

	async function load(file?: File) {
		if (!file || file.size > 24 * 1024) return saver.fail(i.invalid);
		let input: unknown;
		try {
			input = JSON.parse(await file.text());
			if (!input || typeof input !== 'object' || !('version' in input) || input.version !== 1 ||
				Object.keys(input).some(k => !Object.hasOwn(me.component_layout, k))) throw Error();
		} catch {
			return saver.fail(i.invalid);
		}
		await saver.run(async () => apply((await api.componentPreview(input)).layout), i.review);
	}

	async function save() {
		const value = clone(draft);
		await saver.run(async () => {
			const saved = await api.putLayout(value);
			if (session.me) session.me.component_layout = saved;
			if (same(value, draft)) draft = clone(saved);
		});
	}

	const categories = ['badges', 'activities'] as const;
</script>

<section id="builder" class="block" aria-labelledby="builder-title">
	<div class="block-head"><h2 id="builder-title">{i.title}</h2><p>{i.lead}</p></div>
	<div class="actions">
		<button class="btn btn-small" disabled={saver.saving} onclick={() => saver.run(async () => apply((await api.componentPreview({ version: 1 })).layout), i.review)}>{i.reset}</button>
		<button class="btn btn-small" disabled={!!error || busy} onclick={() => downloadText('statuscord-layout.json', JSON.stringify(draft, null, 2))}>{i.export}</button>
		<button class="btn btn-small" disabled={saver.saving} onclick={() => upload?.click()}>{i.import}</button>
		<input type="file" hidden accept=".json,application/json" bind:this={upload} aria-label={i.import}
			onchange={(e) => { void load(e.currentTarget.files?.[0]); e.currentTarget.value = ''; }} />
	</div>
	<div class="builder">
		<div class="controls">
			{#key revision}
				<div class="panel">
					<h3>{i.order}</h3><p class="small muted">{i.priority}</p>
					<WidgetArranger available={modules} bind:widgets={draft.modules} />
					<Switch label={i.avatar} bind:checked={draft.avatar} />
					<ColorField label={i.colors} bind:value={draft.accent_color} />
				</div>
				<div class="panel">
					{#each categories as category}
						{@const choices = preview?.[category] ?? []}
						<h3>{i.modules[category]}</h3>
						{#if category === 'badges'}
							<label class="limit">{i.maxBadges} <input type="number" min="0" max="6" required bind:value={draft.max_badges} /></label>
						{:else}
							<label class="limit">{i.maxActivities} <input type="number" min="0" max="10" required bind:value={draft.max_activities} /></label>
						{/if}
						<label><input type="checkbox" checked={draft[category] === null}
							onchange={(e) => draft[category] = e.currentTarget.checked ? null : choices.map(c => c.id)} />
							{i.all}</label>
						{#if draft[category] !== null}
							{#if choices.length || draft[category]?.length}
								<h4>{i.choose}</h4>
								{#key JSON.stringify(choices)}
									<WidgetArranger available={choices} bind:widgets={() => draft[category] ?? [], value => draft[category] = value} />
								{/key}
							{:else}
								<p class="small muted">{i.empty}</p>
							{/if}
						{/if}
					{/each}
				</div>
				<div class="panel">
					<label for="component-text">{i.text}</label>
					<textarea id="component-text" maxlength="1000" rows="4" bind:value={draft.markdown}></textarea>
					<p class="muted small">{i.textHelp}</p>
					<h3>{i.modules.links}</h3>
					<p class="muted small">{i.links}</p>
					<Switch label={i.profileLinks} bind:checked={draft.profile_links} />
					{#each draft.links as link, index}
						<div class="link">
							<label>{t.profile.linkLabel}<input type="text" maxlength="32" bind:value={link.label} /></label>
							<label>{i.emoji}<input type="text" maxlength="32" value={link.emoji ?? ''} oninput={(e) => link.emoji = e.currentTarget.value || null} /></label>
							<label class="url">{t.profile.linkUrl}<input type="url" placeholder="https://" autocomplete="off" maxlength="512" bind:value={link.url} /></label>
							<button type="button" class="btn btn-quiet btn-small" onclick={() => draft.links.splice(index, 1)}>{t.common.remove}</button>
						</div>
					{/each}
					<button type="button" class="btn" disabled={draft.links.length >= 4} onclick={() => draft.links.push({label: '', url: '', emoji: null})}>{t.profile.addLink}</button>
					<h3>{i.modules.connections}</h3>
					<Switch label={i.overflowMenu} description={i.overflowMenuHelp} bind:checked={draft.overflow_menu} />
					<Switch label={i.connectionIconsOnly} disabled={draft.overflow_menu} bind:checked={draft.connection_icons_only} />
				</div>
			{/key}
		</div>
		<aside aria-busy={busy}>
			<div class="preview">
				<h3>{i.preview}</h3>
				{#if preview}<Preview {preview} />{/if}
				{#if busy}<span class="small muted" role="status">{i.loading}</span>{/if}
				{#if error}<p class="small error" role="alert">{error}</p>{/if}
				<p class="muted small">{i.note}</p>
				<button class="btn btn-quiet btn-small" onclick={() => refresh++}>{i.refresh}</button>
				<SaveBar {saver} {dirty} label={i.save} blocked={busy || !!error} onsave={save} ondiscard={() => apply(me.component_layout)} />
			</div>
		</aside>
	</div>
</section>

<style>
	#builder, .panel, .controls, .preview, aside { min-width: 0; }
	#builder, .panel, .controls, .builder, .preview { display: grid; grid-template-columns: minmax(0, 1fr); gap: .85rem; }
	.actions { display: flex; flex-wrap: wrap; gap: .55rem; }
	.builder { align-items: start; gap: 1.25rem; }
	.preview { padding: 1rem; border-radius: var(--r-l); background: var(--panel); border: 1px solid var(--line); }
	.limit { display: flex; justify-content: space-between; align-items: center; }
	input[type='number'] { color: var(--text); background: var(--ground-deep); border-radius: var(--r-s); font: inherit; padding: .4rem; width: 5rem; border: 1px solid var(--line-strong); }
	.link { display: grid; grid-template-columns: minmax(0, 1fr) 5em; gap: .55rem; padding: .65rem 0; border-top: 1px solid var(--line); }
	.link button { justify-self: start; }
	.url { grid-column: 1 / -1; }
	.error { color: var(--danger); }
	@media (min-width: 48rem) {
		.builder { grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); }
		aside { position: sticky; top: 7.5rem; max-height: calc(100dvh - 8rem); overflow: auto; }
	}
	@media (min-width: 64rem) {
		aside { top: 5rem; max-height: calc(100dvh - 6rem); }
	}
</style>

<script lang="ts">
	import { onDestroy } from 'svelte';
	import { api, ApiError, describeError } from '#lib/api.js';
	import { fmt, language, t } from '#lib/i18n/index.js';
	import type { CardConfig, PreviewFormat, ProfileOverrides, Visibility } from '#lib/types.js';

	interface Props {
		card: CardConfig;
		visibility: Visibility;
		profile: ProfileOverrides;
	}

	let { card, visibility, profile }: Props = $props();
	const uid = $props.id();

	let format = $state<PreviewFormat>('html');
	let status = $state<'loading' | 'ready' | 'unavailable' | 'error'>('loading');
	let pending = $state(false);
	let html = $state('');
	let svgUrl = $state<string | null>(null);
	let errorMessage = $state('');
	let frame: HTMLIFrameElement | undefined = $state();
	let frameHeight = $state(320);

	const DEBOUNCE_MS = 450;

	$effect(() => {
		// Serialising tracks every nested field, so any edit schedules a new preview.
		const body = JSON.stringify({ card, visibility, profile });
		const wanted = format;
		const lang = language.current;
		const controller = new AbortController();
		pending = true;
		const timer = setTimeout(async () => {
			try {
				const parsed = JSON.parse(body) as { card: CardConfig; visibility: Visibility; profile: ProfileOverrides };
				const text = await api.preview({ ...parsed, format: wanted }, controller.signal, lang);
				if (controller.signal.aborted) return;
				if (wanted === 'svg') {
					const url = URL.createObjectURL(new Blob([text], { type: 'image/svg+xml' }));
					if (svgUrl) URL.revokeObjectURL(svgUrl);
					svgUrl = url;
				} else {
					html = text;
				}
				status = 'ready';
			} catch (err) {
				if (controller.signal.aborted) return;
				if (err instanceof ApiError && [404, 405, 501].includes(err.status)) {
					status = 'unavailable';
				} else {
					status = 'error';
					errorMessage = describeError(err, {
						network: t.common.networkError,
						rateLimited: t.errors.rateLimited,
						forbidden: t.errors.forbidden
					});
				}
			} finally {
				if (!controller.signal.aborted) pending = false;
			}
		}, DEBOUNCE_MS);
		return () => {
			clearTimeout(timer);
			controller.abort();
		};
	});

	onDestroy(() => {
		if (svgUrl) URL.revokeObjectURL(svgUrl);
	});

	function measure() {
		const doc = frame?.contentDocument;
		if (!frame || !doc?.documentElement) return;
		// The root's scrollHeight includes the old viewport and cannot shrink on a layout change.
		const height = Math.ceil(doc.body.getBoundingClientRect().height);
		frameHeight = Math.min(Math.max(height, 120), 1400);
	}

	function onFrameLoad() {
		measure();
		const doc = frame?.contentDocument;
		doc?.querySelectorAll('img').forEach((img) => img.addEventListener('load', measure, { once: true }));
		setTimeout(measure, 600);
	}

	function selectTab(next: PreviewFormat) {
		if (next !== format) {
			format = next;
			status = 'loading';
		}
	}

	function onTabKeydown(event: KeyboardEvent) {
		if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
			event.preventDefault();
			const next: PreviewFormat = format === 'html' ? 'svg' : 'html';
			selectTab(next);
			document.getElementById(`${uid}-tab-${next}`)?.focus();
		}
	}
</script>

<div class="preview">
	<div class="bar">
		<div class="tabs" role="tablist" aria-label={t.studio.previewTabs}>
			{#each [['html', t.studio.previewHtml], ['svg', t.studio.previewSvg]] as const as [id, label] (id)}
				<button
					type="button"
					role="tab"
					id="{uid}-tab-{id}"
					aria-selected={format === id}
					aria-controls="{uid}-panel"
					tabindex={format === id ? 0 : -1}
					onclick={() => selectTab(id)}
					onkeydown={onTabKeydown}>{label}</button
				>
			{/each}
		</div>
		<span class="busy" class:on={pending && status !== 'unavailable'} aria-hidden="true">{t.studio.previewLoading}</span>
	</div>

	<div
		class="stage"
		class:transparent={card.transparent}
		id="{uid}-panel"
		role="tabpanel"
		aria-labelledby="{uid}-tab-{format}"
		aria-busy={pending}
	>
		{#if status === 'unavailable'}
			<div class="placeholder">
				<div class="ghost" aria-hidden="true">
					<span class="g-avatar"></span>
					<span class="g-lines"><span></span><span></span><span></span></span>
				</div>
				<p>{t.studio.previewUnavailable}</p>
			</div>
		{:else if status === 'error'}
			<div class="placeholder" role="alert">
				<p>{fmt(t.studio.previewError, { message: errorMessage })}</p>
			</div>
		{:else if format === 'html' && html}
			<iframe
				bind:this={frame}
				title={t.studio.previewFrameTitle}
				sandbox="allow-same-origin"
				referrerpolicy="no-referrer"
				srcdoc={html}
				onload={onFrameLoad}
				style:height="{frameHeight}px"
			></iframe>
		{:else if format === 'svg' && svgUrl}
			<img src={svgUrl} alt={t.studio.previewFrameTitle} />
		{:else}
			<div class="placeholder"><p class="muted">{t.studio.previewLoading}</p></div>
		{/if}
	</div>
	<p class="note">{t.studio.previewNote}</p>
</div>

<style>
	.preview {
		display: grid;
		gap: 0.6rem;
	}
	.bar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
	}
	.tabs {
		display: inline-flex;
		padding: 0.2rem;
		border: 1px solid var(--line);
		border-radius: var(--r-m);
		background: var(--ground-deep);
	}
	[role='tab'] {
		min-height: 2.4rem;
		padding: 0.3rem 0.85rem;
		border: 0;
		border-radius: calc(var(--r-m) - 3px);
		background: transparent;
		color: var(--muted);
		font: inherit;
		font-size: var(--fs-small);
		font-weight: 650;
		cursor: pointer;
	}
	[role='tab'][aria-selected='true'] {
		background: var(--raised-hover);
		color: var(--text);
	}
	.busy {
		font-size: 0.8125rem;
		color: var(--faint);
		opacity: 0;
		transition: opacity 200ms;
	}
	.busy.on {
		opacity: 1;
	}
	.stage {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		place-items: center;
		min-height: 14rem;
		padding: 1rem;
		border: 1px solid var(--line);
		border-radius: var(--r-l);
		background:
			radial-gradient(90% 70% at 50% 0%, rgb(255 255 255 / 0.04), transparent 70%),
			var(--ground-deep);
		overflow: hidden;
	}
	.stage.transparent {
		background-color: #1a2b31;
		background-image:
			linear-gradient(45deg, #23363d 25%, transparent 25%, transparent 75%, #23363d 75%),
			linear-gradient(45deg, #23363d 25%, transparent 25%, transparent 75%, #23363d 75%);
		background-size: 18px 18px;
		background-position:
			0 0,
			9px 9px;
	}
	iframe {
		display: block;
		width: 100%;
		border: 0;
		background: transparent;
		color-scheme: dark;
	}
	img {
		display: block;
		max-width: 100%;
		height: auto;
	}
	.placeholder {
		display: grid;
		justify-items: center;
		gap: 1rem;
		max-width: 26rem;
		text-align: center;
		color: var(--muted);
		font-size: var(--fs-small);
	}
	.ghost {
		display: flex;
		gap: 0.9rem;
		align-items: center;
		width: min(100%, 18rem);
		padding: 1rem;
		border: 1px dashed var(--line-strong);
		border-radius: var(--r-l);
	}
	.g-avatar {
		width: 3rem;
		height: 3rem;
		border-radius: 50%;
		background: var(--raised);
		flex: none;
	}
	.g-lines {
		display: grid;
		gap: 0.45rem;
		flex: 1;
	}
	.g-lines span {
		height: 0.5rem;
		border-radius: 1rem;
		background: var(--raised);
	}
	.g-lines span:nth-child(2) {
		width: 70%;
	}
	.g-lines span:nth-child(3) {
		width: 45%;
		background: var(--signal-soft);
	}
	.note {
		font-size: 0.8125rem;
		color: var(--faint);
	}
</style>

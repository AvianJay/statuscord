<script lang="ts">
	import { fmt, t } from '#lib/i18n/index.js';
	import { copyText } from '#lib/clipboard.js';

	interface Props {
		title: string;
		description?: string;
		code: string;
		/** Render on one line with horizontal scrolling (URLs, keys). */
		inline?: boolean;
		emphasis?: boolean;
	}

	let { title, description = '', code, inline = false, emphasis = false }: Props = $props();
	const id = $props.id();
	let status = $state<'idle' | 'copied' | 'failed'>('idle');
	let timer: ReturnType<typeof setTimeout> | undefined;
	let pre: HTMLElement | undefined = $state();

	async function copy() {
		clearTimeout(timer);
		const ok = await copyText(code);
		status = ok ? 'copied' : 'failed';
		if (!ok && pre) {
			const range = document.createRange();
			range.selectNodeContents(pre);
			const sel = window.getSelection();
			sel?.removeAllRanges();
			sel?.addRange(range);
		}
		timer = setTimeout(() => (status = 'idle'), 2500);
	}
</script>

<figure class="copy" class:emphasis aria-labelledby="{id}-t">
	<figcaption>
		<span class="title" id="{id}-t">{title}</span>
		{#if description}<span class="desc">{description}</span>{/if}
	</figcaption>
	<div class="body" class:inline>
		<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
		<pre bind:this={pre} tabindex="0" aria-label={title}><code>{code}</code></pre>
		<button type="button" class="btn btn-small copy-btn" onclick={copy} aria-label={fmt(t.common.copyLabel, { what: title })}>
			{status === 'copied' ? t.common.copied : t.common.copy}
		</button>
	</div>
	<span class="visually-hidden" role="status" aria-live="polite">
		{status === 'copied' ? t.common.copied : status === 'failed' ? t.common.copyFailed : ''}
	</span>
	{#if status === 'failed'}<p class="failed small">{t.common.copyFailed}</p>{/if}
</figure>

<style>
	.copy {
		margin: 0;
		display: grid;
		gap: 0.5rem;
		min-width: 0;
	}
	figcaption {
		display: grid;
		gap: 0.1rem;
	}
	.title {
		font-weight: 650;
	}
	.desc {
		color: var(--muted);
		font-size: var(--fs-small);
	}
	.body {
		position: relative;
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto;
		align-items: start;
		gap: 0.5rem;
		padding: 0.6rem 0.6rem 0.6rem 0.85rem;
		border: 1px solid var(--line);
		border-radius: var(--r-m);
		background: var(--ground-deep);
	}
	.emphasis .body {
		border-color: var(--signal);
		background: rgb(255 181 71 / 0.06);
	}
	pre {
		margin: 0;
		padding-block: 0.4rem;
		overflow-x: auto;
		max-height: 18rem;
		font-size: 0.8125rem;
		line-height: 1.55;
		white-space: pre;
		color: #cfe0e3;
		scrollbar-width: thin;
	}
	.body:not(.inline) pre {
		white-space: pre-wrap;
		word-break: break-all;
	}
	.copy-btn {
		position: sticky;
		top: 0;
	}
	.failed {
		color: var(--signal-strong);
	}
</style>
